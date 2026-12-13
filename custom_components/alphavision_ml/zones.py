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
"""What kind of zone is this: fire, door, window or motion."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.config_entries import ConfigEntry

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
