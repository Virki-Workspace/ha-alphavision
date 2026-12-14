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
"""Diagnostics download. Codes, key and address are removed."""
from __future__ import annotations

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST

from .const import CONF_SHARED_KEY, CONF_USER_CODE, DOMAIN

REDACT = {CONF_HOST, CONF_SHARED_KEY, CONF_USER_CODE, "user_name", "mac", "serial_number", "device_id"}


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    return {
        "entry": async_redact_data({"data": dict(entry.data), "options": dict(entry.options)}, REDACT),
        "sections": data.get("sections"),
        "section_names": coordinator.section_names,
        "sections_in_use": coordinator.sections_in_use,
        # Raw section arrangement answer (0x0131), to confirm its layout.
        "section_names_raw": coordinator.section_names_raw.hex() if coordinator.section_names_raw else None,
        "zones": {
            idx: {k: z.get(k) for k in ("name", "status", "bypassed", "sensor_type", "reaction", "section")}
            | {"record_rest": coordinator.input_arrangement.get(idx, {}).get("record_rest")}
            for idx, z in data.get("inputs", {}).items()
        },
        "intrusion_sections": sorted(data.get("intrusion_sections", set())),
        "last_event": async_redact_data(dict(coordinator.last_event or {}), REDACT),
        "walk_test": {"active": coordinator.walk_test_active, "seen": coordinator.walk_test_seen},
        "equipment": async_redact_data(dict(coordinator.equipment), REDACT),
        "panel_time": coordinator.panel_time.isoformat() if coordinator.panel_time else None,
        "outputs": coordinator.outputs,
        "faults": {g: sorted(i) for g, i in coordinator.faults.items()},
        "faults_known": sorted(coordinator.faults_known),
        # Raw answers, to confirm their layout. The equipment answer is cut before
        # the device id, which holds the serial number and MAC address.
        "raw": _raw(coordinator),
    }


def _raw(coordinator) -> dict:
    """Raw answers; the equipment answer cut before the device id (serial number, MAC)."""
    raw = dict(coordinator.raw)
    hexed = raw.get("equipment")
    if hexed:
        data = bytes.fromhex(hexed)
        keep = 20  # message version and software version only, when the layout is not understood
        if len(data) > 1 and data[1] == 1:
            # ML layout: texts ending in a zero byte. Keep version, date and name; of the
            # rest only the length of each part, to learn the layout without the contents.
            parts = data[2:].split(b"\x00")
            keep = 2 + sum(len(part) + 1 for part in parts[:3])
            raw["equipment_rest_lengths"] = [len(part) for part in parts[3:]]
        elif coordinator.equipment.get("name") is not None and len(data) > 19:
            keep = 20 + data[19] + 6  # name and the maximum numbers, not the device id
        raw["equipment"] = data[:keep].hex()
    return raw
