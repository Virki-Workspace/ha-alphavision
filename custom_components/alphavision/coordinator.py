#
# Copyright 2026 Virki
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
"""Data update coordinator: full poll every 30 s, live updates in between."""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import AlphaVisionClient
from .const import (
    AUTH_FAILURE_LIMIT,
    CONF_SECTION_NAMES,
    DOMAIN,
    EVENT_ENTRY_DELAY_IDS,
    EVENT_EXIT_DELAY_IDS,
    EVENT_INTRUSION,
    EVENT_PANEL,
    EVENT_WALK_TEST,
    EVENT_SECTION_ARMED,
    EVENT_SECTION_DISARMED,
    MANUFACTURER,
    MODEL,
    SECTION_NOT_PROGRAMMED,
    ZONE_ALARM,
    ZONE_DISABLED,
    ZONE_MASKING,
    ZONE_TAMPER,
)

_LOGGER = logging.getLogger(__name__)

MAX_SECTIONS = 8  # AlphaVision ML. Sections reported as not programmed are skipped.


_PLACEHOLDER = re.compile(
    r"^(SECTIE|SECTION|SECTOR|BEREICH|SECCI[OÓ]N|AREA|PARTITION|GEBIED)\s*\d+$|VRIJE TEKST|FREE TEXT", re.I
)


def parse_section_names(raw: bytes | None, sections: list[int]) -> dict[int, str]:
    """Section names from the section arrangement answer (0x0131).

    The layout is not documented. The readable text fields are used, in order,
    only when there is exactly one per programmed section and the programmed
    sections are 1..n. Default names such as "SECTIE 2" are left out.
    """
    if not raw or not sections or sorted(sections) != list(range(1, len(sections) + 1)):
        return {}
    fields, current = [], bytearray()
    for byte in raw[3:] + b"\x00":
        if 0x20 <= byte < 0x7F:
            current.append(byte)
        else:
            text = current.decode("ascii").strip()
            if text:
                fields.append(text)
            current = bytearray()
    if len(fields) != len(sections):
        return {}
    if not all(len(f) >= 2 and any(ch.isalpha() for ch in f) for f in fields):
        return {}
    return {idx: name for idx, name in enumerate(fields, start=1) if not _PLACEHOLDER.search(name)}


def parse_name_option(value: str | None) -> dict[int, str]:
    """'1=Huis, 2=Garage' into {1: 'Huis', 2: 'Garage'}."""
    names: dict[int, str] = {}
    for part in str(value or "").replace(";", ",").split(","):
        number, sep, name = part.partition("=")
        if sep and number.strip().isdigit() and name.strip():
            names[int(number.strip())] = name.strip()
    return names


POLL_INTERVAL = timedelta(seconds=30)  # full poll; also keeps the connection alive
LISTEN_INTERVAL = 1.0  # seconds between reads of what the panel pushed
ZONE_REFRESH = 2.0  # ask for zone status this often when the panel pushes nothing


class AlphaVisionCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls sections and zones and handles what the panel pushes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: AlphaVisionClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_status",
            update_interval=POLL_INTERVAL,
        )
        self.client = client
        self.operation_lock = asyncio.Lock()
        self.input_arrangement: dict[int, dict[str, Any]] = {}
        # Section names: from the panel, overruled by the options.
        self.section_names_raw: bytes | None = None
        self.section_names: dict[int, str] = {}
        self._tamper_issues: set[int] = set()
        self.intrusion_sections: set[int] = set()
        self.last_event: dict[str, Any] | None = None
        # Who last armed or disarmed, per section (from events).
        self.changed_by: dict[int, str] = {}
        # Sections in exit delay (arming) or entry delay (pending), from events.
        self.arming_sections: set[int] = set()
        self.pending_sections: set[int] = set()
        self._handshake_failures = 0
        self._listener: asyncio.Task | None = None
        # Walk test (Home Assistant only, sends nothing to the panel).
        self.walk_test_active = False
        self.walk_test_seen: dict[int, str] = {}
        self.walk_test_last: str | None = None
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=entry.title,
            configuration_url=None,
        )

    # --- setup / teardown --------------------------------------------------

    async def async_load_arrangement(self) -> None:
        """Download the zone names once (separate connection, closed afterwards)."""
        try:
            if await self.client.connect():
                arr = await self.client.get_input_arrangement()
                self.input_arrangement = arr.get("inputs", {}) if arr else {}
                _LOGGER.debug("Zone arrangement: %s zones", len(self.input_arrangement))
                try:
                    self.section_names_raw = await self.client.get_section_arrangement()
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("Section names not read: %s", err)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Zone arrangement download failed (non-fatal): %s", err)
        finally:
            await self.client.disconnect()

    def resolve_section_names(self) -> None:
        """After the first poll, when the programmed sections are known."""
        sections = sorted((self.data or {}).get("sections", {}))
        self.section_names = {
            **parse_section_names(self.section_names_raw, sections),
            **parse_name_option(self.config_entry.options.get(CONF_SECTION_NAMES)),
        }

    def start_listener(self) -> None:
        if self._listener is None:
            self._listener = self.config_entry.async_create_background_task(
                self.hass, self._listen(), f"{DOMAIN}_listener"
            )

    async def async_shutdown(self) -> None:
        if self._listener:
            self._listener.cancel()
            self._listener = None
        await super().async_shutdown()
        await self.client.disconnect()

    def set_walk_test(self, active: bool) -> None:
        self.walk_test_active = active
        if active:
            self.walk_test_seen = {}
            self.walk_test_last = None
        self.async_update_listeners()

    # --- connection problems ----------------------------------------------

    def _connection_ok(self) -> None:
        self._handshake_failures = 0
        for issue in ("panel_busy", "panel_unreachable"):
            ir.async_delete_issue(self.hass, DOMAIN, f"{issue}_{self.config_entry.entry_id}")

    def _connection_failed(self) -> None:
        error = self.client.last_error
        entry_id = self.config_entry.entry_id
        if error == "handshake":
            self._handshake_failures += 1
            if self._handshake_failures >= AUTH_FAILURE_LIMIT:
                self._handshake_failures = 0
                raise ConfigEntryAuthFailed("The panel does not accept the encryption key")
        issue = "panel_busy" if error in ("busy", "handshake") else "panel_unreachable"
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            f"{issue}_{entry_id}",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=issue,
            translation_placeholders={"title": self.config_entry.title},
        )

    def _update_tamper_issues(self, zones: dict[int, dict[str, Any]]) -> None:
        """A repair notice per tampered or masked zone, removed when it is in order again."""
        entry_id = self.config_entry.entry_id
        tampered = {idx for idx, z in zones.items() if z["status"] & (ZONE_TAMPER | ZONE_MASKING)}
        for idx in tampered - self._tamper_issues:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"zone_tamper_{entry_id}_{idx}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="zone_tamper",
                translation_placeholders={"title": self.config_entry.title, "zone": zones[idx]["name"]},
            )
        for idx in self._tamper_issues - tampered:
            ir.async_delete_issue(self.hass, DOMAIN, f"zone_tamper_{entry_id}_{idx}")
        self._tamper_issues = tampered

    # --- parsing -----------------------------------------------------------

    def _parse_zones(self, raw: bytes) -> dict[int, dict[str, Any]]:
        zones: dict[int, dict[str, Any]] = {}
        for input_idx, info in self.input_arrangement.items():
            pos = 3 + (input_idx - 1) * 2
            if pos >= len(raw):
                break
            status = raw[pos]
            if (status & 0x0F) == ZONE_DISABLED:
                continue
            zones[input_idx] = {
                "status": status & 0x0F,
                "bypassed": bool(status & 0x10),  # bit meaning still to confirm
                "low_battery": bool(status & 0x40),  # bit meaning still to confirm
                "name": info["name"],
                "sensor_type": info.get("sensor_type", 0),
                "reaction": info.get("reaction", 0),
            }
        return zones

    def _handle_events(self) -> bool:
        """Process events collected by the client and fire them on the HA bus."""
        changed = False
        while self.client.events:
            event = self.client.events.pop(0)
            changed = True
            self.last_event = event
            secs = set(event.get("sections") or [])
            if event["id"] in EVENT_EXIT_DELAY_IDS:
                self.arming_sections |= secs
            elif event["id"] in EVENT_ENTRY_DELAY_IDS:
                self.pending_sections |= secs
            elif event["id"] in (EVENT_SECTION_ARMED, EVENT_SECTION_DISARMED, EVENT_INTRUSION):
                self.arming_sections -= secs
                self.pending_sections -= secs
            if event["id"] == EVENT_INTRUSION:
                self.intrusion_sections.update(event.get("sections") or [])
            elif event["id"] == EVENT_SECTION_DISARMED:
                self.intrusion_sections.difference_update(event.get("sections") or [])
            if event["id"] in (EVENT_SECTION_ARMED, EVENT_SECTION_DISARMED) and event.get("user_name"):
                for sec in event.get("sections") or []:
                    self.changed_by[sec] = event["user_name"]
            self.hass.bus.async_fire(EVENT_PANEL, {"entry_id": self.config_entry.entry_id, **event})
        return changed

    def _apply_pushed(self, data: dict[str, Any]) -> bool:
        """Merge pushed zone status and keypad arm/disarm into data."""
        changed = False
        if self.client.last_zone_status is not None:
            data["inputs"] = self._parse_zones(self.client.last_zone_status)
            self.client.last_zone_status = None
            changed = True
            self._update_tamper_issues(data["inputs"])
        if self.client.section_state_events:
            data["sections"].update(self.client.section_state_events)
            self.client.section_state_events.clear()
            changed = True
        if self._handle_events():
            changed = True
        if self.walk_test_active:
            now = dt_util.now().isoformat(timespec="seconds")
            for idx, zone in data.get("inputs", {}).items():
                if zone["status"] & ZONE_ALARM and idx not in self.walk_test_seen:
                    self.walk_test_seen[idx] = now
                    self.walk_test_last = zone["name"]
                    changed = True
                    self.hass.bus.async_fire(
                        EVENT_WALK_TEST,
                        {
                            "entry_id": self.config_entry.entry_id,
                            "zone": idx,
                            "zone_name": zone["name"],
                            "tested": len(self.walk_test_seen),
                            "total": len(data.get("inputs", {})),
                        },
                    )
        if self.client.last_device_status is not None:
            data["device_status"] = self.client.last_device_status
            self.client.last_device_status = None
            changed = True
        data["intrusion_sections"] = set(self.intrusion_sections)
        data["arming_sections"] = set(self.arming_sections)
        data["pending_sections"] = set(self.pending_sections)
        return changed

    # --- full poll ---------------------------------------------------------

    async def _async_update_data(self) -> dict[str, Any]:
        client = self.client
        async with self.operation_lock:
            try:
                if not client._connected or not client.writer:
                    if not await client.connect():
                        self._connection_failed()
                        raise UpdateFailed(f"Cannot connect to the panel ({client.last_error})")
                self._connection_ok()

                await client.drain_events()

                section_resp = await client.get_status(range(1, MAX_SECTIONS + 1))
                if not section_resp:
                    await client.disconnect()
                    if await client.connect():
                        section_resp = await client.get_status(range(1, MAX_SECTIONS + 1))
                    if not section_resp:
                        raise UpdateFailed("No section status after retry")

                input_resp = await client.get_input_status()
                if not input_resp:
                    raise UpdateFailed("No zone status")

                data: dict[str, Any] = {"sections": {}, "inputs": {}}
                raw = section_resp["data"]
                for i in range(0, len(raw) - 1, 2):
                    sec, state = raw[i], raw[i + 1]
                    if sec != 0xFF and state != SECTION_NOT_PROGRAMMED:
                        data["sections"][sec] = state
                client.last_zone_status = input_resp["data"]
                if self.data is None or "device_status" not in self.data:
                    await client.get_device_status()  # read only; layout still to map
                elif self.data:
                    data["device_status"] = self.data["device_status"]
                self._apply_pushed(data)
                return data

            except (UpdateFailed, ConfigEntryAuthFailed):
                raise
            except Exception as err:  # noqa: BLE001
                await client.disconnect()
                raise UpdateFailed(f"Poll error: {err}") from err

    # --- live updates ------------------------------------------------------

    async def _listen(self) -> None:
        """Read what the panel pushes (zone changes, events) between full polls.

        Zones report whether or not the system is armed. If the panel pushes no
        zone change, the zone status is requested every ZONE_REFRESH seconds.
        """
        loop = asyncio.get_running_loop()
        last_zone_request = loop.time()
        while True:
            await asyncio.sleep(LISTEN_INTERVAL)
            if self.data is None or self.operation_lock.locked() or not self.client._connected:
                continue
            try:
                async with self.operation_lock:
                    handled = await self.client.drain_events()
                    if not handled and loop.time() - last_zone_request >= ZONE_REFRESH:
                        last_zone_request = loop.time()
                        resp = await self.client.get_input_status()
                        if resp and self._parse_zones(resp["data"]) != self.data.get("inputs"):
                            self.client.last_zone_status = resp["data"]
                            handled = 1
                    if not handled:
                        continue
                    if self.client.last_zone_status is not None:
                        last_zone_request = loop.time()
                    data = {
                        "sections": dict(self.data.get("sections", {})),
                        "inputs": dict(self.data.get("inputs", {})),
                        "device_status": self.data.get("device_status"),
                    }
                    changed = self._apply_pushed(data)
                if changed:
                    self.async_set_updated_data(data)
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Listener error: %s", err)
