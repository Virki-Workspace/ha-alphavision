#
# Copyright 2024 unii-security (Original)
# Copyright 2026 andy911850 (Modifications)
# Copyright 2026 Virki (Modifications: coordinator module, options reload)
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
"""The Alphatronics panel integration (generic interface)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .client import AlphaVisionClient
from .const import CONF_SHARED_KEY, DOMAIN, MANUFACTURER, MODEL_ZONE
from .coordinator import AlphaVisionCoordinator
from .entity import zone_identifier
from .zones import find_area, short_name

PLATFORMS: list[Platform] = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    shared_key = entry.options.get(CONF_SHARED_KEY, entry.data.get(CONF_SHARED_KEY))
    client = AlphaVisionClient(entry.data[CONF_HOST], entry.data[CONF_PORT], shared_key)
    coordinator = AlphaVisionCoordinator(hass, entry, client)
    await coordinator.async_load_arrangement()
    await coordinator.async_config_entry_first_refresh()
    coordinator.resolve_section_names()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    _register_devices(hass, entry, coordinator)
    _remove_unused_sections(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start_listener()
    entry.async_on_unload(entry.add_update_listener(_update_listener))
    return True


def _remove_unused_sections(hass: HomeAssistant, entry: ConfigEntry, coordinator: AlphaVisionCoordinator) -> None:
    """Remove the entities of sections the panel marks as not in use (made by earlier versions)."""
    unused = set((coordinator.data or {}).get("sections", {})) - set(coordinator.sections_in_use)
    if not unused:
        return
    ent_reg = er.async_get(hass)
    for sec in unused:
        for key in (f"section_{sec}", f"section_{sec}_ready"):
            platform = "alarm_control_panel" if key == f"section_{sec}" else "binary_sensor"
            entity_id = ent_reg.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
            if entity_id:
                ent_reg.async_remove(entity_id)


def _register_devices(hass: HomeAssistant, entry: ConfigEntry, coordinator: AlphaVisionCoordinator) -> None:
    """The panel, and each zone as its own device linked to it.

    A new zone device goes into the area whose name starts with the zone's room
    number ("0.08 PIR KEUKEN" into "0.08 Keuken"). Existing devices keep the area
    the user gave them. In its own room a zone is named without the room number,
    because Home Assistant already shows the area.
    """
    registry = dr.async_get(hass)
    panel = registry.async_get_or_create(config_entry_id=entry.entry_id, **coordinator.device_info)
    # Home Assistant 2026.10 and later look devices up per config entry.
    new_api = hasattr(registry, "async_get_device_by_identifier")
    for input_id, zone in (coordinator.data or {}).get("inputs", {}).items():
        identifier = zone_identifier(coordinator, input_id)
        if new_api:
            existing = registry.async_get_device_by_identifier(identifier, entry.entry_id)
            link = {"via_device_id": panel.id}
        else:
            existing = registry.async_get_device(identifiers={identifier})
            link = {"via_device": next(iter(coordinator.device_info["identifiers"]))}
        area_id = existing.area_id if existing else find_area(hass, zone["name"])
        device = registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={identifier},
            manufacturer=MANUFACTURER,
            model=MODEL_ZONE,
            name=short_name(hass, zone["name"], area_id),
            **link,
        )
        if existing is None and area_id:
            registry.async_update_device(device.id, area_id=area_id)


async def _update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator: AlphaVisionCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
    return unload_ok
