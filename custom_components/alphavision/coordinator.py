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
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo, format_mac
from homeassistant.util import dt as dt_util
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import AlphaVisionClient
from .discovery import async_discover
from .events import event_type, fault_change
from .panelinfo import build_time, find_time, parse_equipment, parse_outputs
from .const import (
    AUTH_FAILURE_LIMIT,
    CONF_OUTPUTS,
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


SECTION_RECORD = 18  # 2 bytes (flags, meaning to confirm) + 16 bytes name, seen on firmware 5.08


def parse_section_names(raw: bytes | None, sections: list[int]) -> dict[int, str]:
    """Section names from the section arrangement answer (0x0131).

    Seen on an AlphaVision ML (firmware 5.08): one record of 18 bytes per section,
    section 1 first: 2 bytes, then the name in 16 bytes padded with spaces. Default
    names such as "SECTIE 2" are left out, so those sections keep a translated name.
    """
    if not raw or len(raw) % SECTION_RECORD:
        return {}
    names: dict[int, str] = {}
    for idx in range(len(raw) // SECTION_RECORD):
        field = raw[idx * SECTION_RECORD + 2 : (idx + 1) * SECTION_RECORD]
        name = field.decode("latin-1").replace("\x00", " ").strip()
        if idx + 1 not in sections or not name or not name.isprintable() or _PLACEHOLDER.search(name):
            continue
        names[idx + 1] = name
    return names


def parse_sections_in_use(raw: bytes | None, sections: list[int]) -> list[int]:
    """Sections the panel marks as in use in the section arrangement answer (0x0131).

    Seen on an AlphaVision ML (firmware 5.08): the first 2 bytes of each section record
    are 01 for the sections in use and 00 for the others, while the section status still
    reports every section as disarmed. Without a clear answer all sections are kept.
    """
    if not raw or len(raw) % SECTION_RECORD or len(raw) // SECTION_RECORD < max(sections, default=0):
        return list(sections)
    used = [sec for sec in sections if any(raw[(sec - 1) * SECTION_RECORD : (sec - 1) * SECTION_RECORD + 2])]
    return used or list(sections)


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
CLOCK_INTERVAL = timedelta(hours=1)  # read the panel clock this often
CLOCK_TRUST = timedelta(days=1)  # set the clock only if it reads within this of HA time
CLOCK_CHECK = timedelta(minutes=2)  # after setting, it must read within this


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
        self.sections_in_use: list[int] = []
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
        # Faults from events: group -> active items. A group is "known" once an
        # event for it arrived or its state was restored after a restart.
        self.faults: dict[str, set[str]] = {}
        self.faults_known: set[str] = set()
        # Panel information (read only) and the raw answers, for diagnostics.
        self.equipment: dict[str, Any] = {}
        self.raw: dict[str, str | None] = {}
        self.panel_time = None
        self.clock_read_at = None
        self.outputs: dict[int, bool] = {}
        self._outputs_supported = True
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
                await self._read_panel_info()
                await self._read_outputs()  # once, for the raw answer in the diagnostics
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Zone arrangement download failed (non-fatal): %s", err)
        finally:
            await self.client.disconnect()

    async def _read_panel_info(self) -> None:
        """Equipment information and the panel clock; read only, never fatal."""
        try:
            raw = await self.client.get_equipment_information()
            self.raw["equipment"] = raw.hex() if raw else None
            self.equipment = parse_equipment(raw)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Equipment information not read: %s", err)
        info = self.equipment
        if info.get("software_version"):
            self.device_info["sw_version"] = info["software_version"]
        if info.get("name"):
            self.device_info["model"] = info["name"]
        if info.get("serial_number"):
            self.device_info["serial_number"] = info["serial_number"]
        if info.get("mac"):
            self.device_info["connections"] = {(CONNECTION_NETWORK_MAC, info["mac"])}
        if not info.get("mac") or not info.get("name"):
            await self._read_network_answer()
        await self._read_clock()

    async def _read_network_answer(self) -> None:
        """Model, firmware and MAC address from the panel's answer to the network search."""
        try:
            found = await async_discover(timeout=1.5)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Network search not possible: %s", err)
            return
        panel = next((p for p in found if p.get("host") == self.client.ip), None)
        if not panel:
            return
        if panel.get("model") and not self.equipment.get("name"):
            self.equipment["name"] = panel["model"]
            self.device_info["model"] = panel["model"]
        if panel.get("version") and not self.equipment.get("software_version"):
            self.equipment["software_version"] = panel["version"]
            self.device_info["sw_version"] = panel["version"]
        if panel.get("mac"):
            self.equipment["mac"] = format_mac(panel["mac"])
            self.device_info["connections"] = {(CONNECTION_NETWORK_MAC, self.equipment["mac"])}

    async def _read_clock(self) -> bytes | None:
        try:
            raw = await self.client.get_date_time()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Panel clock not read: %s", err)
            return None
        self.raw["clock"] = raw.hex() if raw else None
        self.clock_read_at = dt_util.utcnow()
        found = find_time(raw)
        self.panel_time = (
            found[2].replace(tzinfo=dt_util.get_default_time_zone()) if found else None
        )
        return raw

    async def _read_outputs(self) -> None:
        if not self._outputs_supported:
            return
        try:
            raw = await self.client.get_output_status()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Output status not read: %s", err)
            raw = None
        if raw is None:
            # No answer: stop asking, so the poll is not slowed down.
            self._outputs_supported = False
            return
        self.raw["outputs"] = raw.hex()
        self.outputs = parse_outputs(raw)

    async def async_sync_clock(self) -> str | None:
        """Set the panel clock to Home Assistant's local time. Only on request.

        Refused unless the clock answer reads as a time within a day of Home
        Assistant's (so its layout is understood), and checked by reading it back.
        Returns None when done, else the reason.
        """
        async with self.operation_lock:
            if not await self.client.connect():
                return "the alarm panel cannot be reached"
            raw = await self._read_clock()
            if raw is None:
                return "the panel did not give its clock"
            if self.panel_time is None or abs(self.panel_time - dt_util.now()) > CLOCK_TRUST:
                return "the panel clock answer is not understood, so nothing was written"
            payload = build_time(raw, dt_util.now().replace(tzinfo=None))
            if payload is None:
                return "the panel clock answer is not understood, so nothing was written"
            answer = await self.client.set_date_time(payload)
            self.raw["clock_write_answer"] = answer.hex() if answer else None
            self.raw["clock_before_write"] = raw.hex()
            await self._read_clock()
        self.async_update_listeners()
        if answer is None:
            return "the panel did not confirm the new time"
        if self.panel_time is None or abs(self.panel_time - dt_util.now()) > CLOCK_CHECK:
            return "the panel clock does not show the new time; check it on the keypad"
        return None

    async def async_set_output(self, output: int, on: bool, code: str) -> int | None:
        async with self.operation_lock:
            if not await self.client.connect():
                return None
            result = await self.client.set_output(output, on, code)
            if result == 1:
                self.outputs[output] = on
            await self._read_outputs()
        self.async_update_listeners()
        return result

    def restore_fault(self, group: str, items: list[str]) -> None:
        """State of a fault group from before a restart, until a new event arrives."""
        if group not in self.faults_known:
            self.faults_known.add(group)
            self.faults[group] = set(items)

    def resolve_section_names(self) -> None:
        """After the first poll, when the programmed sections are known."""
        sections = sorted((self.data or {}).get("sections", {}))
        self.sections_in_use = parse_sections_in_use(self.section_names_raw, sections)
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
                "section": info.get("section"),
            }
        return zones

    def _handle_events(self) -> bool:
        """Process events collected by the client and fire them on the HA bus."""
        changed = False
        while self.client.events:
            event = self.client.events.pop(0)
            changed = True
            event["type"], event["category"] = event_type(event["id"])
            fault = fault_change(event)
            if fault:
                group, item, active = fault
                self.faults_known.add(group)
                items = self.faults.setdefault(group, set())
                if active:
                    items.add(item)
                elif item in items:
                    items.discard(item)
                elif len(items) <= 1 or not (event.get("zone_name") or event.get("device_name")):
                    # The restore names the device differently, or not at all: with one
                    # open fault in the group (or no name), the group is in order.
                    items.clear()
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
                if self.clock_read_at is None or dt_util.utcnow() - self.clock_read_at >= CLOCK_INTERVAL:
                    await self._read_clock()
                if self.config_entry.options.get(CONF_OUTPUTS, "").strip():
                    await self._read_outputs()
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
