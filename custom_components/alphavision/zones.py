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
"""What kind of zone is this, and in which room is it."""
from __future__ import annotations

import re

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar

from .const import CONF_FIRE_ZONE_TYPES, DEFAULT_FIRE_ZONE_TYPES

# Checked in this order; the first match wins.
_NAME_WORDS = (
    (BinarySensorDeviceClass.SMOKE, ("ROOK", "SMOKE", "BRAND", "FIRE", "HUMO", "INCENDIO", "RAUCH", "FEUER")),
    (BinarySensorDeviceClass.CO, (" CO ", "CO-", "KOOLMONOXIDE", "MONOXIDE", "MONOXID")),
    (BinarySensorDeviceClass.MOISTURE, ("WATER", "LEKKAGE", "LEAK", "AGUA", "WASSER")),
    (BinarySensorDeviceClass.SAFETY, ("PANIEK", "OVERVAL", "PANIC", "HOLDUP", "PANICO", "PÁNICO", "UBERFALL", "ÜBERFALL")),
    (BinarySensorDeviceClass.VIBRATION, ("GLAS", "GLASS", "VIDRIO", "TRILLING", "VIBRATION")),
    (BinarySensorDeviceClass.DOOR, ("DEUR", "DOOR", "PUERTA", "TÜR", "TUER", "POORT", "GARAGE")),
    (BinarySensorDeviceClass.WINDOW, ("RAAM", "WINDOW", "VENTANA", "FENSTER")),
)


def fire_types(entry: ConfigEntry) -> set[int]:
    raw = entry.options.get(CONF_FIRE_ZONE_TYPES, DEFAULT_FIRE_ZONE_TYPES)
    return {int(p) for p in str(raw).replace(";", ",").split(",") if p.strip().isdigit()}


def zone_device_class(zone: dict, entry: ConfigEntry) -> BinarySensorDeviceClass:
    """Zone type codes configured as fire win; otherwise the zone name decides."""
    if zone.get("sensor_type") in fire_types(entry):
        return BinarySensorDeviceClass.SMOKE
    upper = f" {(zone.get('name') or '').upper()} "
    for cls, words in _NAME_WORDS:
        if any(w in upper for w in words):
            return cls
    return BinarySensorDeviceClass.MOTION


def is_fire_zone(zone: dict, entry: ConfigEntry) -> bool:
    return zone_device_class(zone, entry) == BinarySensorDeviceClass.SMOKE


# A zone name that starts with a room number, such as "0.08 PIR KEUKEN".
_ROOM = re.compile(r"^\s*(\d+(?:\.\d+)+)(?![\w.])")


def room_number(name: str | None) -> str | None:
    match = _ROOM.match(name or "")
    return match.group(1) if match else None


def short_name(hass: HomeAssistant, zone_name: str, area_id: str | None) -> str:
    """The zone name without its room number when the device is in that room.

    Home Assistant puts the area in front of entity ids and names, so
    "0.08 PIR KEUKEN" in area "0.08 Kitchen" becomes "PIR KEUKEN". Anywhere else
    the full name stays.
    """
    number = room_number(zone_name)
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    if not number or area is None or room_number(area.name) != number:
        return zone_name
    return _ROOM.sub("", zone_name, count=1).strip(" -") or zone_name


def find_area(hass: HomeAssistant, zone_name: str | None) -> str | None:
    """The area whose name starts with the zone's room number, if exactly one does."""
    number = room_number(zone_name)
    if not number:
        return None
    found = [
        area.id
        for area in ar.async_get(hass).async_list_areas()
        if room_number(area.name) == number
    ]
    return found[0] if len(found) == 1 else None
