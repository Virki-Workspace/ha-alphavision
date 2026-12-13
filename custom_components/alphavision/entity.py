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
"""Base entities: panel-wide entities belong to the panel, zone entities to their zone."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AlphaVisionCoordinator


def zone_identifier(coordinator: AlphaVisionCoordinator, input_id: int) -> tuple[str, str]:
    return (DOMAIN, f"{coordinator.config_entry.entry_id}_zone_{input_id}")


class AlphaVisionEntity(CoordinatorEntity[AlphaVisionCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: AlphaVisionCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_device_info = coordinator.device_info

    def zone(self, input_id: int) -> dict | None:
        return ((self.coordinator.data or {}).get("inputs") or {}).get(input_id)


class AlphaVisionZoneEntity(AlphaVisionEntity):
    """An entity of one zone. The zone is its own device, linked to the panel."""

    def __init__(self, coordinator: AlphaVisionCoordinator, key: str, input_id: int) -> None:
        super().__init__(coordinator, key)
        self._input_id = input_id
        self._attr_device_info = DeviceInfo(identifiers={zone_identifier(coordinator, input_id)})
