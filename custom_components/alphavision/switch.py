#
# Copyright 2024 unii-security (Original)
# Copyright 2026 andy911850 (Modifications)
# Copyright 2026 Virki (Modifications: opt-in only, no default code, no fire zones)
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
"""Bypass switches per zone. Only created when enabled in the options."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_ENABLE_BYPASS, CONF_USER_CODE, DOMAIN
from .coordinator import AlphaVisionCoordinator
from .entity import AlphaVisionEntity
from .zones import is_fire_zone

RESULTS = {1: "OK", 2: "authentication failed", 3: "not allowed"}


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator: AlphaVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SwitchEntity] = [AlphaVisionWalkTestSwitch(coordinator)]
    if entry.options.get(CONF_ENABLE_BYPASS, False):
        entities += [
            AlphaVisionBypassSwitch(coordinator, input_id)
            for input_id, zone in (coordinator.data or {}).get("inputs", {}).items()
            # Never offer bypass for fire zones.
            if not is_fire_zone(zone, entry)
        ]
    async_add_entities(entities)


class AlphaVisionWalkTestSwitch(AlphaVisionEntity, SwitchEntity):
    """Walk test in Home Assistant: records which zones detect. Sends nothing to the panel."""

    _attr_translation_key = "walk_test"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "walk_test")

    @property
    def is_on(self) -> bool:
        return self.coordinator.walk_test_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.set_walk_test(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.set_walk_test(False)


class AlphaVisionBypassSwitch(AlphaVisionEntity, SwitchEntity):
    _attr_translation_key = "bypass"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlphaVisionCoordinator, input_id: int) -> None:
        super().__init__(coordinator, f"input_{input_id}_bypass")
        self._input_id = input_id
        self._attr_translation_placeholders = {"zone": coordinator.data["inputs"][input_id]["name"]}

    @property
    def is_on(self) -> bool | None:
        zone = self.zone(self._input_id)
        return None if zone is None else zone.get("bypassed", False)

    async def _set(self, bypass: bool) -> None:
        entry = self.coordinator.config_entry
        code = entry.options.get(CONF_USER_CODE, entry.data.get(CONF_USER_CODE))
        if not code:
            raise HomeAssistantError("No user code configured")
        client = self.coordinator.client
        async with self.coordinator.operation_lock:
            if not await client.connect():
                raise HomeAssistantError("Cannot reach the alarm panel")
            fn = client.bypass_input if bypass else client.unbypass_input
            result = await fn(self._input_id, str(code))
        await self.coordinator.async_request_refresh()
        if result != 1:
            raise HomeAssistantError(f"Panel refused: {RESULTS.get(result, result)}")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
