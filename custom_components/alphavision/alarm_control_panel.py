#
# Copyright 2024 unii-security (Original)
# Copyright 2026 andy911850 (Modifications)
# Copyright 2026 Virki (Modifications: sections from panel, home/away, optional codes)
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
"""Alarm control panels: one per section plus one for the whole system."""
from __future__ import annotations

import logging

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
    CodeFormat,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_HOME_SECTIONS,
    CONF_REQUIRE_CODE_ARM,
    CONF_REQUIRE_CODE_DISARM,
    CONF_USER_CODE,
    DEFAULT_HOME_SECTIONS,
    DOMAIN,
    SECTION_ARMED,
)
from .coordinator import AlphaVisionCoordinator
from .entity import AlphaVisionEntity

_LOGGER = logging.getLogger(__name__)

ARM_RESULTS = {1: "armed", 2: "not ready for arming", 3: "not authorised"}
DISARM_RESULTS = {1: "disarmed", 2: "system error", 3: "not authorised"}


def _option(entry: ConfigEntry, key: str, default=None):
    return entry.options.get(key, entry.data.get(key, default))


def parse_sections(value: str | None) -> list[int]:
    """Parse '1, 2' into [1, 2]."""
    out = []
    for part in str(value or "").replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: AlphaVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    sections = sorted(coordinator.data.get("sections", {}).keys()) or [1]
    # One entity per section in use; the whole system keeps every section, as before.
    in_use = [sec for sec in sections if sec in coordinator.sections_in_use] or sections
    entities: list[AlarmControlPanelEntity] = [
        AlphaVisionSectionAlarm(coordinator, entry, [sec], f"section_{sec}") for sec in in_use
    ]
    entities.append(AlphaVisionSectionAlarm(coordinator, entry, sections, "master", system=True))
    async_add_entities(entities)


class AlphaVisionSectionAlarm(AlphaVisionEntity, AlarmControlPanelEntity):
    """A section, or the whole system when system=True."""

    def __init__(
        self,
        coordinator: AlphaVisionCoordinator,
        entry: ConfigEntry,
        sections: list[int],
        key: str,
        system: bool = False,
    ) -> None:
        super().__init__(coordinator, key)
        self._entry = entry
        self._sections = sections
        self._system = system
        if system:
            self._attr_translation_key = "system"
        elif name := coordinator.section_names.get(sections[0]):
            self._attr_name = name  # as programmed in the panel or set in the options
        else:
            self._attr_translation_key = "section"
            self._attr_translation_placeholders = {"section": str(sections[0])}
        features = AlarmControlPanelEntityFeature.ARM_AWAY
        if system:
            features |= AlarmControlPanelEntityFeature.ARM_HOME | AlarmControlPanelEntityFeature.ARM_NIGHT
        self._attr_supported_features = features

    # --- codes -------------------------------------------------------------

    @property
    def _stored_code(self) -> str | None:
        raw = _option(self._entry, CONF_USER_CODE)
        return str(raw).strip() or None if raw else None

    @property
    def _code_needed_arm(self) -> bool:
        return bool(_option(self._entry, CONF_REQUIRE_CODE_ARM, False)) or not self._stored_code

    @property
    def _code_needed_disarm(self) -> bool:
        return bool(_option(self._entry, CONF_REQUIRE_CODE_DISARM, False)) or not self._stored_code

    @property
    def code_format(self) -> CodeFormat | None:
        if self._code_needed_arm or self._code_needed_disarm:
            return CodeFormat.NUMBER
        return None

    @property
    def code_arm_required(self) -> bool:
        return self._code_needed_arm

    def _code_for(self, typed: str | None, needed: bool) -> str:
        """The code to send to the panel. A typed code is checked by the panel itself."""
        typed = (typed or "").strip()
        if needed:
            if not typed:
                raise HomeAssistantError("A code is required")
            return typed
        code = typed or self._stored_code
        if not code:
            raise HomeAssistantError("No user code configured")
        return code

    # --- state -------------------------------------------------------------

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        data = self.coordinator.data
        if not data:
            return None
        states = [data["sections"].get(sec) for sec in self._sections]
        if any(sec in data.get("intrusion_sections", set()) for sec in self._sections):
            return AlarmControlPanelState.TRIGGERED
        if all(s is None for s in states):
            return None
        if any(sec in data.get("pending_sections", set()) for sec in self._sections):
            return AlarmControlPanelState.PENDING
        if any(sec in data.get("arming_sections", set()) for sec in self._sections):
            return AlarmControlPanelState.ARMING
        armed = [sec for sec, s in zip(self._sections, states) if s == SECTION_ARMED]
        if not armed:
            return AlarmControlPanelState.DISARMED
        if self._system and set(armed) != set(self._sections):
            return AlarmControlPanelState.ARMED_HOME
        return AlarmControlPanelState.ARMED_AWAY

    @property
    def changed_by(self) -> str | None:
        names = [self.coordinator.changed_by.get(sec) for sec in self._sections]
        return next((n for n in names if n), None)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data or {}
        return {
            "sections": self._sections,
            "section_states": {sec: data.get("sections", {}).get(sec) for sec in self._sections},
        }

    # --- commands ----------------------------------------------------------

    async def _send(self, sections: list[int], code: str, arm: bool) -> None:
        client = self.coordinator.client
        async with self.coordinator.operation_lock:
            if not await client.connect():
                raise HomeAssistantError("Cannot reach the alarm panel")
            if arm:
                results = await client.arm_sections(sections, code)
            else:
                results = await client.disarm_sections(sections, code)
        names = ARM_RESULTS if arm else DISARM_RESULTS
        failed = {sec: names.get(r, str(r)) for sec, r in results.items() if r != 1}
        if not results:
            raise HomeAssistantError("No answer from the alarm panel")
        await self.coordinator.async_request_refresh()
        if failed:
            raise HomeAssistantError(f"Panel refused: {failed}")

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        await self._send(self._sections, self._code_for(code, self._code_needed_disarm), arm=False)

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        await self._send(self._sections, self._code_for(code, self._code_needed_arm), arm=True)

    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        home = [s for s in parse_sections(_option(self._entry, CONF_HOME_SECTIONS, DEFAULT_HOME_SECTIONS)) if s in self._sections]
        if not home:
            raise HomeAssistantError("No home sections configured")
        await self._send(home, self._code_for(code, self._code_needed_arm), arm=True)

    async def async_alarm_arm_night(self, code: str | None = None) -> None:
        await self.async_alarm_arm_home(code)
