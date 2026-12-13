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
"""Base entity: every entity belongs to the one panel device."""
from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import AlphaVisionCoordinator


class AlphaVisionEntity(CoordinatorEntity[AlphaVisionCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: AlphaVisionCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_device_info = coordinator.device_info

    def zone(self, input_id: int) -> dict | None:
        return ((self.coordinator.data or {}).get("inputs") or {}).get(input_id)
