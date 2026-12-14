"""Test fixtures: a fake panel instead of a network connection."""
from unittest.mock import patch

import pytest

import custom_components.alphavision.config_flow  # noqa: F401  (patch target for every test)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def no_network_search():
    """No UDP broadcast in tests unless a test sets its own answer."""
    with patch("custom_components.alphavision.discovery.async_discover", return_value=[]) as mock, patch(
        "custom_components.alphavision.config_flow.async_discover", mock
    ), patch("custom_components.alphavision.coordinator.async_discover", mock):
        yield mock


def equipment_answer(version="5.08", name="AlphaVision ML", device_id="A12345678-943190000001"):
    """Equipment information (0x0143), message version 3 as on the UNii."""
    head = bytes([0x00, 0x03]) + version.encode().ljust(17)
    body = bytes([len(name)]) + name.encode() + b"\x00\xc8\x10\x08\x00\x64"
    return head + body + bytes([len(device_id)]) + device_id.encode()


def ml_equipment_answer(rest=b"\x00\x01\x02SECRET-SERIAL\x00"):
    """Equipment information as the AlphaVision ML sends it (message version 1, firmware 5.08)."""
    return b"\x00\x01" + b"5.08\x00" + b"Jun 29 2022\x00" + b"AlphaVision ML\x00" + rest


def section_records(*names):
    """The section arrangement answer as the panel sends it (seen on firmware 5.08)."""
    return b"".join(b"\x00\x01" + n.encode().ljust(16) for n in names)


class FakeClient:
    """Behaves like AlphaVisionClient with two sections and three zones."""

    def __init__(self, ip, port=6502, shared_key=None):
        self.ip = ip
        self._connected = False
        self.writer = None
        self.events = []
        self.section_state_events = {}
        self.last_zone_status = None
        self.last_device_status = None
        self.last_error = None
        self.sections = {1: 3, 2: 2}  # 1 ready, 2 disarmed
        self.zones = bytearray(3 + 2 * 3)
        self.sent = []
        self.section_names_raw = section_records("HUIS", "GARAGE")
        self.equipment = equipment_answer()
        # Clock answer: one byte, then year, month, day, hour, minute, second.
        self.clock = bytes([0x00, 26, 12, 13, 21, 15, 0])
        self.output_states = bytes(8)
        self.output_supported = True

    async def connect(self):
        self._connected = True
        self.writer = object()
        return True

    async def disconnect(self):
        self._connected = False
        self.writer = None

    async def get_device_status(self):
        self.last_device_status = b"\x01\x02"
        return self.last_device_status

    async def drain_events(self):
        return 0

    async def get_input_arrangement(self):
        return {"inputs": {
            1: {"name": "0.01 DEUR VOOR", "sensor_type": 1, "reaction": 1},
            2: {"name": "0.02 PIR HAL", "sensor_type": 2, "reaction": 2},
            3: {"name": "1.01 ROOK OVERLOOP", "sensor_type": 9, "reaction": 9},
        }}

    async def get_section_arrangement(self):
        # One record of 18 bytes per section: 2 bytes, then 16 bytes name.
        return self.section_names_raw

    async def get_status(self, sections=range(1, 9)):
        data = b"".join(bytes([s, self.sections.get(s, 0)]) for s in sections)
        return {"command": 0x0117, "data": data}

    async def get_input_status(self):
        return {"command": 0x0105, "data": bytes(self.zones)}

    async def arm_sections(self, sections, code):
        self.sent.append(("arm", list(sections), code))
        for s in sections:
            self.sections[s] = 1
        return {s: 1 for s in sections}

    async def disarm_sections(self, sections, code):
        self.sent.append(("disarm", list(sections), code))
        for s in sections:
            self.sections[s] = 2
        return {s: 1 for s in sections}

    async def clear_alarm_memory(self, code):
        self.sent.append(("clear", code))
        return True

    async def bypass_input(self, i, code):
        return 1

    async def unbypass_input(self, i, code):
        return 1

    async def get_equipment_information(self):
        return self.equipment

    async def get_date_time(self):
        return self.clock

    async def set_date_time(self, data):
        self.sent.append(("clock", data))
        self.clock = data
        return b"\x01"

    async def get_output_status(self):
        return self.output_states if self.output_supported else None

    async def set_output(self, output, on, code):
        self.sent.append(("output", output, on, code))
        states = bytearray(self.output_states)
        states[output - 1] = 1 if on else 0
        self.output_states = bytes(states)
        return 1
