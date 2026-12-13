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
"""Clear the panel's alarm memory (experimental: payload not yet confirmed)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_USER_CODE, DOMAIN
from .coordinator import AlphaVisionCoordinator
from .entity import AlphaVisionEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AlphaVisionClearAlarmMemoryButton(hass.data[DOMAIN][entry.entry_id])])


class AlphaVisionClearAlarmMemoryButton(AlphaVisionEntity, ButtonEntity):
    _attr_translation_key = "clear_alarm_memory"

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
