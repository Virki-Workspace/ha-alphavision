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
"""Buttons: clear the alarm memory (experimental) and set the panel clock."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_USER_CODE, DOMAIN
from .coordinator import AlphaVisionCoordinator
from .entity import AlphaVisionEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([AlphaVisionClearAlarmMemoryButton(coordinator), AlphaVisionSyncClockButton(coordinator)])


class AlphaVisionClearAlarmMemoryButton(AlphaVisionEntity, ButtonEntity):
    _attr_translation_key = "clear_alarm_memory"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "clear_alarm_memory")

    async def async_press(self) -> None:
        entry = self.coordinator.config_entry
        code = entry.options.get(CONF_USER_CODE, entry.data.get(CONF_USER_CODE))
        if not code:
            raise HomeAssistantError("No user code configured")
        client = self.coordinator.client
        async with self.coordinator.operation_lock:
            if not await client.connect():
                raise HomeAssistantError("Cannot reach the alarm panel")
            ok = await client.clear_alarm_memory(str(code))
        self.coordinator.intrusion_sections.clear()
        await self.coordinator.async_request_refresh()
        if not ok:
            raise HomeAssistantError("The panel did not confirm clearing the alarm memory")


class AlphaVisionSyncClockButton(AlphaVisionEntity, ButtonEntity):
    """Set the panel clock to Home Assistant's local time. Never done automatically."""

    _attr_translation_key = "sync_clock"
    _attr_entity_category = EntityCategory.CONFIG
    # Off until the panel's clock answer has been confirmed on a real panel.
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "sync_clock")

    async def async_press(self) -> None:
        reason = await self.coordinator.async_sync_clock()
        if reason:
            raise HomeAssistantError(f"Panel clock not set: {reason}")
