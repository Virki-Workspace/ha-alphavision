#
# Copyright 2024 unii-security (Original)
# Copyright 2026 andy911850 (Modifications)
# Copyright 2026 Virki (Modifications: zone kinds, tamper/masking, fire, intrusion, ready)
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
"""Binary sensors: zones, tamper, fire, intrusion and ready-to-arm per section."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN, SECTION_READY, ZONE_ALARM, ZONE_MASKING, ZONE_TAMPER
from .coordinator import AlphaVisionCoordinator
from .entity import AlphaVisionEntity, AlphaVisionZoneEntity
from .zones import is_fire_zone, zone_device_class


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator: AlphaVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    entities: list[BinarySensorEntity] = []
    for input_id in data.get("inputs", {}):
        entities.append(AlphaVisionZoneSensor(coordinator, input_id))
        entities.append(AlphaVisionZoneTamperSensor(coordinator, input_id))
    for sec in sorted(data.get("sections", {})):
        entities.append(AlphaVisionReadySensor(coordinator, sec))
    entities.append(AlphaVisionFireSensor(coordinator))
    entities.append(AlphaVisionIntrusionSensor(coordinator))
    async_add_entities(entities)


class AlphaVisionZoneSensor(AlphaVisionZoneEntity, BinarySensorEntity):
    """A zone: on when the zone detects (open door, movement, smoke).

    The main entity of its zone device, so it carries the zone name as programmed in the panel.
    """

    _attr_name = None

    def __init__(self, coordinator: AlphaVisionCoordinator, input_id: int) -> None:
        super().__init__(coordinator, f"input_{input_id}", input_id)
        zone = coordinator.data["inputs"][input_id]
        self._attr_device_class = zone_device_class(zone, coordinator.config_entry)

    @property
    def is_on(self) -> bool | None:
        zone = self.zone(self._input_id)
        return None if zone is None else bool(zone["status"] & ZONE_ALARM)

    @property
    def extra_state_attributes(self):
        zone = self.zone(self._input_id) or {}
        status = zone.get("status", 0)
        return {
            "zone": self._input_id,
            "tamper": bool(status & ZONE_TAMPER),
            "masking": bool(status & ZONE_MASKING),
            "bypassed": zone.get("bypassed", False),
            "sensor_type": zone.get("sensor_type"),
            "reaction": zone.get("reaction"),
        }


class AlphaVisionZoneTamperSensor(AlphaVisionZoneEntity, BinarySensorEntity):
    """On when the detector is opened, removed or masked. A repair notice is raised too."""

    _attr_device_class = BinarySensorDeviceClass.TAMPER
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "zone_tamper"

    def __init__(self, coordinator: AlphaVisionCoordinator, input_id: int) -> None:
        super().__init__(coordinator, f"input_{input_id}_tamper", input_id)

    @property
    def is_on(self) -> bool | None:
        zone = self.zone(self._input_id)
        return None if zone is None else bool(zone["status"] & (ZONE_TAMPER | ZONE_MASKING))


class AlphaVisionReadySensor(AlphaVisionEntity, BinarySensorEntity):
    """On when a disarmed section is ready to arm (no zone open)."""

    _attr_translation_key = "section_ready"

    def __init__(self, coordinator: AlphaVisionCoordinator, section: int) -> None:
        super().__init__(coordinator, f"section_{section}_ready")
        self._section = section
        name = coordinator.section_names.get(section)
        if name:
            self._attr_translation_key = "section_ready_named"
            self._attr_translation_placeholders = {"name": name}
        else:
            self._attr_translation_placeholders = {"section": str(section)}

    @property
    def is_on(self) -> bool | None:
        state = (self.coordinator.data or {}).get("sections", {}).get(self._section)
        return None if state is None else state == SECTION_READY


class AlphaVisionFireSensor(AlphaVisionEntity, BinarySensorEntity):
    """On when any fire zone detects."""

    _attr_device_class = BinarySensorDeviceClass.SMOKE
    _attr_translation_key = "fire"

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "fire")

    def _active(self) -> list[str]:
        entry = self.coordinator.config_entry
        zones = (self.coordinator.data or {}).get("inputs", {}).values()
        return [z["name"] for z in zones if is_fire_zone(z, entry) and z["status"] & ZONE_ALARM]

    @property
    def is_on(self) -> bool:
        return bool(self._active())

    @property
    def extra_state_attributes(self):
        return {"zones": self._active()}


class AlphaVisionIntrusionSensor(AlphaVisionEntity, BinarySensorEntity):
    """On when an armed section has an intrusion alarm (until disarmed)."""

    _attr_device_class = BinarySensorDeviceClass.SAFETY
    _attr_translation_key = "intrusion"

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "intrusion")

    @property
    def is_on(self) -> bool:
        return bool((self.coordinator.data or {}).get("intrusion_sections"))

    @property
    def extra_state_attributes(self):
        return {"sections": sorted((self.coordinator.data or {}).get("intrusion_sections", set()))}
