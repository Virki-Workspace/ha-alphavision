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
"""Event types of the AlphaVision ML and the faults they start or end.

The event id in EventOccured (0x0102) is the position in the panel's event list.
Seen on firmware 5.08: 1 intrusion, 25 armed, 28 disarmed. The other ids follow
the same list; types are named in our own words.
"""
from __future__ import annotations

# id: (type, category). Categories: alarm, alarm_restore, arming, fault,
# fault_restore, tamper, tamper_restore, bypass, system.
EVENT_TYPES: dict[int, tuple[str, str]] = {
    0: ("none", "system"),
    1: ("intrusion", "alarm"),
    2: ("intrusion_zone_blocked", "bypass"),
    3: ("intrusion_restore", "alarm_restore"),
    4: ("intrusion_zone_unblocked", "bypass"),
    5: ("tamper", "tamper"),
    6: ("tamper_zone_blocked", "bypass"),
    7: ("tamper_restore", "tamper_restore"),
    8: ("tamper_zone_unblocked", "bypass"),
    9: ("hold_up", "alarm"),
    10: ("hold_up_zone_blocked", "bypass"),
    11: ("hold_up_restore", "alarm_restore"),
    12: ("hold_up_zone_unblocked", "bypass"),
    13: ("fire", "alarm"),
    14: ("fire_zone_blocked", "bypass"),
    15: ("fire_restore", "alarm_restore"),
    16: ("fire_zone_unblocked", "bypass"),
    17: ("medical", "alarm"),
    18: ("medical_zone_blocked", "bypass"),
    19: ("medical_restore", "alarm_restore"),
    20: ("medical_zone_unblocked", "bypass"),
    21: ("technical", "alarm"),
    22: ("technical_zone_blocked", "bypass"),
    23: ("technical_restore", "alarm_restore"),
    24: ("technical_zone_unblocked", "bypass"),
    25: ("armed", "arming"),
    26: ("armed_home", "arming"),
    27: ("armed_quick", "arming"),
    28: ("disarmed", "arming"),
    29: ("mains_failure", "fault"),
    30: ("mains_restore", "fault_restore"),
    31: ("battery_low", "fault"),
    32: ("battery_restore", "fault_restore"),
    33: ("panel_tamper", "tamper"),
    34: ("panel_tamper_restore", "tamper_restore"),
    35: ("phone_line_fault", "fault"),
    36: ("phone_line_restore", "fault_restore"),
    37: ("wireless_battery_low", "fault"),
    38: ("wireless_battery_restore", "fault_restore"),
    39: ("supervision_fault", "fault"),
    40: ("supervision_restore", "fault_restore"),
    41: ("local_programming", "system"),
    42: ("up_download", "system"),
    43: ("duress", "alarm"),
    44: ("keypad_panic", "alarm"),
    45: ("wrong_code", "tamper"),
    46: ("test_report", "system"),
    47: ("system_start", "system"),
    48: ("installer_menu", "system"),
    49: ("user_menu", "system"),
    50: ("code_changed", "system"),
    51: ("report_failed", "fault"),
    52: ("keypad_panic_restore", "alarm_restore"),
    53: ("jamming", "fault"),
    54: ("jamming_restore", "fault_restore"),
    55: ("inactivity", "alarm"),
    56: ("gsm_module_fault", "fault"),
    57: ("gsm_module_restore", "fault_restore"),
    58: ("ip_module_bus_fault", "fault"),
    59: ("ip_module_bus_restore", "fault_restore"),
    60: ("proximity_reader_bus_fault", "fault"),
    61: ("proximity_reader_bus_restore", "fault_restore"),
    62: ("keypad_bus_fault", "fault"),
    63: ("keypad_bus_restore", "fault_restore"),
    64: ("io_module_bus_fault", "fault"),
    65: ("io_module_bus_restore", "fault_restore"),
    66: ("io_module_tamper", "tamper"),
    67: ("io_module_tamper_restore", "tamper_restore"),
    68: ("io_module_battery_low", "fault"),
    69: ("io_module_battery_restore", "fault_restore"),
    70: ("io_module_mains_failure", "fault"),
    71: ("io_module_mains_restore", "fault_restore"),
    72: ("inactivity_restore", "alarm_restore"),
    73: ("gas", "alarm"),
    74: ("gas_zone_blocked", "bypass"),
    75: ("gas_restore", "alarm_restore"),
    76: ("gas_zone_unblocked", "bypass"),
    77: ("water", "alarm"),
    78: ("water_zone_blocked", "bypass"),
    79: ("water_restore", "alarm_restore"),
    80: ("water_zone_unblocked", "bypass"),
    81: ("temperature", "alarm"),
    82: ("temperature_zone_blocked", "bypass"),
    83: ("temperature_restore", "alarm_restore"),
    84: ("temperature_zone_unblocked", "bypass"),
    85: ("emergency_door", "alarm"),
    86: ("emergency_door_zone_blocked", "bypass"),
    87: ("emergency_door_restore", "alarm_restore"),
    88: ("emergency_door_zone_unblocked", "bypass"),
    89: ("dialler_input", "alarm"),
    90: ("dialler_input_restore", "alarm_restore"),
    91: ("alarm_reset", "alarm_restore"),
    92: ("arming_failed", "arming"),
    93: ("transmitter_1_fault", "fault"),
    94: ("transmitter_1_restore", "fault_restore"),
    95: ("transmitter_2_fault", "fault"),
    96: ("transmitter_2_restore", "fault_restore"),
    97: ("masking", "tamper"),
    98: ("masking_restore", "tamper_restore"),
    99: ("test_mode_on", "system"),
    100: ("test_mode_off", "system"),
    101: ("transmitter_1_test", "system"),
    102: ("transmitter_2_test", "system"),
    103: ("smoke_detector_dirty", "fault"),
    104: ("smoke_detector_dirty_restore", "fault_restore"),
    105: ("knx_module_bus_fault", "fault"),
    106: ("knx_module_bus_restore", "fault_restore"),
    107: ("keypad_tamper", "tamper"),
    108: ("keypad_tamper_restore", "tamper_restore"),
    109: ("walk_test_ok", "system"),
    110: ("ddns_stopped", "fault"),
    111: ("wireless_module_bus_fault", "fault"),
    112: ("wireless_module_bus_restore", "fault_restore"),
    113: ("wireless_module_tamper", "tamper"),
    114: ("wireless_module_tamper_restore", "tamper_restore"),
    115: ("siren_tamper", "tamper"),
    116: ("siren_tamper_restore", "tamper_restore"),
    117: ("siren_battery_low", "fault"),
    118: ("siren_battery_restore", "fault_restore"),
    119: ("siren_supervision_fault", "fault"),
    120: ("siren_supervision_restore", "fault_restore"),
    121: ("ip_module_tamper", "tamper"),
    122: ("ip_module_tamper_restore", "tamper_restore"),
    123: ("ip_module_battery_low", "fault"),
    124: ("ip_module_battery_restore", "fault_restore"),
    125: ("ip_module_mains_failure", "fault"),
    126: ("ip_module_mains_restore", "fault_restore"),
    127: ("ip_transmitter_1_fault", "fault"),
    128: ("ip_transmitter_1_restore", "fault_restore"),
    129: ("ip_transmitter_2_fault", "fault"),
    130: ("ip_transmitter_2_restore", "fault_restore"),
    131: ("cloud_connection_lost", "fault"),
    132: ("cloud_connection_restore", "fault_restore"),
    133: ("io_module_siren_line_tamper", "tamper"),
    134: ("io_module_siren_line_restore", "tamper_restore"),
    135: ("io_module_siren_tamper", "tamper"),
    136: ("io_module_siren_tamper_restore", "tamper_restore"),
    137: ("io_module_expansion_tamper", "tamper"),
    138: ("io_module_expansion_tamper_restore", "tamper_restore"),
    139: ("panel_firmware_update", "system"),
    140: ("wireless_module_firmware_update", "system"),
    141: ("io_module_firmware_update", "system"),
}

# Fault groups, each a binary sensor: group -> {start id: end id}.
FAULT_GROUPS: dict[str, dict[int, int]] = {
    "mains": {29: 30},
    "battery": {31: 32},
    "panel_tamper": {33: 34},
    "device_battery": {37: 38, 68: 69, 117: 118, 123: 124},
    "device_mains": {70: 71, 125: 126},
    "device_tamper": {66: 67, 107: 108, 113: 114, 115: 116, 121: 122, 133: 134, 135: 136, 137: 138},
    "supervision": {39: 40, 119: 120},
    "jamming": {53: 54},
    "communication": {
        35: 36, 56: 57, 58: 59, 60: 61, 62: 63, 64: 65, 93: 94, 95: 96,
        105: 106, 111: 112, 127: 128, 129: 130,
    },
    "smoke_dirty": {103: 104},
    "cloud": {131: 132},
}

_STARTS = {start: group for group, pairs in FAULT_GROUPS.items() for start in pairs}
_ENDS = {end: (group, start) for group, pairs in FAULT_GROUPS.items() for start, end in pairs.items()}


def event_type(event_id: int) -> tuple[str, str]:
    """Type and category of an event id; unknown ids keep their number."""
    return EVENT_TYPES.get(event_id, (f"event_{event_id}", "system"))


def fault_change(event: dict) -> tuple[str, str, bool] | None:
    """(group, item, active) when the event starts or ends a fault, else None.

    The item says what has the fault: the zone or device name from the event,
    else the event type, so two detectors with a low battery are two items.
    """
    event_id = event.get("id")
    if event_id in _STARTS:
        group, start, active = _STARTS[event_id], event_id, True
    elif event_id in _ENDS:
        (group, start), active = _ENDS[event_id], False
    else:
        return None
    item = event.get("zone_name") or event.get("device_name") or EVENT_TYPES[start][0]
    return group, item, active
