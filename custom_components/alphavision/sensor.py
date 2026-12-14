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
"""Last panel event (live only) and walk test progress."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .coordinator import AlphaVisionCoordinator
from .entity import AlphaVisionEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [AlphaVisionLastEventSensor(coordinator), AlphaVisionWalkTestSensor(coordinator), AlphaVisionDeviceStatusSensor(coordinator), AlphaVisionClockSensor(coordinator)]
    )


class AlphaVisionLastEventSensor(AlphaVisionEntity, SensorEntity, RestoreEntity):
    """The last event, kept over a restart until the panel sends a newer one."""

    _attr_translation_key = "last_event"

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "last_event")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if self.coordinator.last_event or last is None or last.state in (None, "unknown", "unavailable"):
            return
        event = {k: v for k, v in last.attributes.items() if k not in ("friendly_name", "icon")}
        event.setdefault("description", last.state)
        if "id" in event:
            self.coordinator.last_event = event
            self.async_write_ha_state()

    @property
    def native_value(self) -> str | None:
        event = self.coordinator.last_event
        if not event:
            return None
        return (event.get("description") or f"Event {event['id']}")[:255]

    @property
    def extra_state_attributes(self):
        event = dict(self.coordinator.last_event or {})
        event.pop("user_number", None)
        return event


class AlphaVisionWalkTestSensor(AlphaVisionEntity, SensorEntity):
    """Number of zones seen during the walk test."""

    _attr_translation_key = "walk_test"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "walk_test_result")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.walk_test_seen)

    @property
    def extra_state_attributes(self):
        zones = (self.coordinator.data or {}).get("inputs", {})
        seen = self.coordinator.walk_test_seen
        return {
            "active": self.coordinator.walk_test_active,
            "last_zone": self.coordinator.walk_test_last,
            "total": len(zones),
            "tested": {zones[i]["name"]: t for i, t in seen.items() if i in zones},
            "not_tested": [z["name"] for i, z in zones.items() if i not in seen],
        }


class AlphaVisionDeviceStatusSensor(AlphaVisionEntity, SensorEntity):
    """Raw device status (modules: mains, battery, tamper). Layout still to be mapped."""

    _attr_translation_key = "device_status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False  # for developers mapping the layout

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "device_status")

    @property
    def native_value(self) -> int | None:
        raw = (self.coordinator.data or {}).get("device_status")
        return None if raw is None else len(raw)

    @property
    def extra_state_attributes(self):
        raw = (self.coordinator.data or {}).get("device_status")
        return {"raw": raw.hex() if raw else None}


class AlphaVisionClockSensor(AlphaVisionEntity, SensorEntity):
    """The panel's own clock, read every hour; the difference with Home Assistant as attribute."""

    _attr_translation_key = "panel_clock"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AlphaVisionCoordinator) -> None:
        super().__init__(coordinator, "panel_clock")

    @property
    def native_value(self):
        return self.coordinator.panel_time

    @property
    def extra_state_attributes(self):
        panel, read_at = self.coordinator.panel_time, self.coordinator.clock_read_at
        if panel is None or read_at is None:
            return {"difference_seconds": None}
        return {"difference_seconds": round((panel - read_at).total_seconds())}
