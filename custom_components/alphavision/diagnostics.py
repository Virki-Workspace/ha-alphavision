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

REDACT = {CONF_HOST, CONF_SHARED_KEY, CONF_USER_CODE, "user_name"}


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    return {
        "entry": async_redact_data({"data": dict(entry.data), "options": dict(entry.options)}, REDACT),
        "sections": data.get("sections"),
        "section_names": coordinator.section_names,
        # Raw section arrangement answer (0x0131), to confirm its layout.
        "section_names_raw": coordinator.section_names_raw.hex() if coordinator.section_names_raw else None,
        "zones": {
            idx: {k: z.get(k) for k in ("name", "status", "bypassed", "sensor_type", "reaction")}
            for idx, z in data.get("inputs", {}).items()
        },
        "intrusion_sections": sorted(data.get("intrusion_sections", set())),
        "last_event": async_redact_data(dict(coordinator.last_event or {}), REDACT),
        "walk_test": {"active": coordinator.walk_test_active, "seen": coordinator.walk_test_seen},
    }
