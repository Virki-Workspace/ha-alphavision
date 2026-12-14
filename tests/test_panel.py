"""Faults from events, panel information, clock, outputs and network search."""
from datetime import datetime
from unittest.mock import patch

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, mock_restore_cache

from custom_components.alphavision.const import DOMAIN
from custom_components.alphavision.events import EVENT_TYPES, fault_change
from custom_components.alphavision.panelinfo import (
    build_time,
    find_time,
    parse_discovery,
    parse_equipment,
    parse_outputs,
)

from .conftest import FakeClient, equipment_answer, ml_equipment_answer
from .test_integration import DATA, _setup, device

REPLY = (
    b"D=2;N=AlphaVision ML;V=5.08;H=http://192.0.2.70:0/;M=94:31:9B:00:00:01;"
    b"I=HOUSE  ;R=6900;G=6502;"
)


def eid(hass, entry, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


# --- pure parsing -------------------------------------------------------------


def test_event_table_matches_known_ids() -> None:
    assert len(EVENT_TYPES) == 142
    assert EVENT_TYPES[1][0] == "intrusion"
    assert EVENT_TYPES[25][0] == "armed"
    assert EVENT_TYPES[28][0] == "disarmed"


def test_fault_change_per_device() -> None:
    assert fault_change({"id": 37, "zone_name": "0.01 DEUR"}) == ("device_battery", "0.01 DEUR", True)
    assert fault_change({"id": 38, "zone_name": "0.01 DEUR"}) == ("device_battery", "0.01 DEUR", False)
    assert fault_change({"id": 29}) == ("mains", "mains_failure", True)
    assert fault_change({"id": 30}) == ("mains", "mains_failure", False)
    assert fault_change({"id": 25}) is None


def test_equipment_information() -> None:
    info = parse_equipment(equipment_answer())
    assert info["software_version"] == "5.08"
    assert info["name"] == "AlphaVision ML"
    assert info["max_zones"] == 200 and info["max_sections"] == 8 and info["max_users"] == 100
    assert info["serial_number"] == "A12345678"
    assert info["mac"] == "94:31:90:00:00:01"
    assert parse_equipment(b"\x00\x09" + bytes(30)) == {}
    assert parse_equipment(None) == {}


def test_equipment_information_ml() -> None:
    info = parse_equipment(ml_equipment_answer())
    assert info == {"software_version": "5.08", "software_date": "Jun 29 2022", "name": "AlphaVision ML"}
    assert parse_equipment(b"\x00\x01" + b"5.08" + bytes(20)) == {"software_version": "5.08", "software_date": ""}


def test_clock_layouts() -> None:
    plain = bytes([0x00, 26, 12, 13, 21, 15, 0])
    assert find_time(plain) == (1, "bin", datetime(2026, 12, 13, 21, 15, 0))
    bcd = bytes([0x26, 0x12, 0x13, 0x21, 0x15, 0x30, 0x07])
    assert find_time(bcd)[1:] == ("bcd", datetime(2026, 12, 13, 21, 15, 30))
    new = build_time(plain, datetime(2027, 1, 2, 3, 4, 5))
    assert new == bytes([0x00, 27, 1, 2, 3, 4, 5])
    assert build_time(bytes([0xFF] * 4), datetime(2027, 1, 2)) is None


def test_output_layouts() -> None:
    assert parse_outputs(bytes([0, 1, 0, 0, 0, 0, 0, 1])) == {1: False, 2: True, 3: False, 4: False, 5: False, 6: False, 7: False, 8: True}
    assert parse_outputs(bytes([2]) + bytes([1] * 8))[1] is True
    assert parse_outputs(bytes([7, 9, 3])) == {}


def test_discovery_reply() -> None:
    info = parse_discovery(REPLY)
    assert info == {"model": "AlphaVision ML", "version": "5.08", "mac": "94:31:9b:00:00:01", "house_id": "HOUSE", "port": 6502}
    assert parse_discovery(b"something else") is None


# --- in Home Assistant ------------------------------------------------------------


async def test_faults_unknown_until_event(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    mains = eid(hass, entry, "binary_sensor", "fault_mains")
    battery = eid(hass, entry, "binary_sensor", "fault_device_battery")
    assert hass.states.get(mains).state == "unknown"
    seen = []
    hass.bus.async_listen(f"{DOMAIN}_event", lambda e: seen.append(e.data))
    fake.events += [{"id": 29, "sections": []}, {"id": 37, "zone_name": "0.01 DEUR VOOR", "sections": []}]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(mains).state == "on"
    assert hass.states.get(battery).attributes["items"] == ["0.01 DEUR VOOR"]
    mains_event = next(e for e in seen if e["id"] == 29)  # the bus does not promise an order
    assert mains_event["type"] == "mains_failure" and mains_event["category"] == "fault"
    fake.events += [{"id": 30, "sections": []}, {"id": 38, "zone_name": "0.01 DEUR VOOR", "sections": []}]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(mains).state == "off"
    assert hass.states.get(battery).state == "off"


async def test_fault_state_restored_after_restart(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, title="Alarm panel", entry_id="restore1")
    entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "binary_sensor", DOMAIN, "restore1_fault_battery", suggested_object_id="alarm_panel_panel_battery"
    )
    mock_restore_cache(hass, [State("binary_sensor.alarm_panel_panel_battery", "on", {"items": ["battery_low"]})])
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=FakeClient("x")):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.alarm_panel_panel_battery").state == "on"


async def test_ml_device_from_network_answer(hass: HomeAssistant, no_network_search) -> None:
    """The ML equipment answer has no MAC address: it comes from the network search."""
    no_network_search.return_value = [parse_discovery(REPLY) | {"host": "192.0.2.70"}]
    entry = MockConfigEntry(domain=DOMAIN, data={**DATA, "host": "192.0.2.70"}, title="Alarm panel")
    entry.add_to_hass(hass)
    fake = FakeClient("192.0.2.70")
    fake.equipment = ml_equipment_answer()
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    found = globals()["device"](hass, entry, entry.entry_id)
    assert found.sw_version == "5.08" and found.model == "AlphaVision ML"
    assert (dr.CONNECTION_NETWORK_MAC, "94:31:9b:00:00:01") in found.connections
    coordinator = hass.data[DOMAIN][entry.entry_id]
    from custom_components.alphavision.diagnostics import _raw

    raw = _raw(coordinator)
    assert b"SECRET" not in bytes.fromhex(raw["equipment"])
    assert raw["equipment_rest_lengths"] == [0, 15, 0]


async def test_panel_information_on_device(hass: HomeAssistant) -> None:
    entry, _ = await _setup(hass)
    device = globals()["device"](hass, entry, entry.entry_id)
    assert device.sw_version == "5.08"
    assert device.model == "AlphaVision ML"
    assert device.serial_number == "A12345678"
    assert (dr.CONNECTION_NETWORK_MAC, "94:31:90:00:00:01") in device.connections


async def test_panel_clock_and_sync(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    clock = eid(hass, entry, "sensor", "panel_clock")
    # The panel keeps local time; Home Assistant shows it as a moment in time.
    shown = dt_util.as_local(dt_util.parse_datetime(hass.states.get(clock).state))
    assert shown.replace(tzinfo=None) == datetime(2026, 12, 13, 21, 15, 0)
    # The button is off until the clock answer is confirmed on a real panel.
    button = eid(hass, entry, "button", "sync_clock")
    assert er.async_get(hass).async_get(button).disabled_by is not None
    now = dt_util.now().replace(tzinfo=None)
    fake.clock = bytes([0x00, now.year - 2000, now.month, now.day, (now.hour + 3) % 24, now.minute, 0])
    assert await coordinator.async_sync_clock() is None
    written = [s for s in fake.sent if s[0] == "clock"]
    assert len(written) == 1 and written[0][1][0] == 0x00


async def test_clock_not_set_when_answer_misread(hass: HomeAssistant) -> None:
    """A clock answer that reads as a time far from now is not understood: nothing is written."""
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    fake.clock = bytes([13, 12, 26, 21, 15, 30])  # day first would read as 2013-12-26
    assert "not understood" in await coordinator.async_sync_clock()
    assert not [s for s in fake.sent if s[0] == "clock"]


async def test_diagnostics_leave_out_serial_and_mac(hass: HomeAssistant) -> None:
    from custom_components.alphavision.diagnostics import async_get_config_entry_diagnostics

    entry, _ = await _setup(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    assert "A12345678" not in text and "943190000001" not in text
    assert bytes.fromhex(diag["raw"]["equipment"]).endswith(b"\x00\xc8\x10\x08\x00\x64")
    assert diag["equipment"]["software_version"] == "5.08"


async def test_outputs_read_once_unless_listed(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    calls = []
    original = fake.get_output_status

    async def counting():
        calls.append(1)
        return await original()

    fake.get_output_status = counting
    await coordinator.async_refresh()
    assert calls == []
    assert coordinator.raw["outputs"] == "00" * 8


async def test_no_output_switches_by_default(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    assert eid(hass, entry, "switch", "output_1") is None


async def test_output_switch_only_when_listed(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass, {"outputs": "3, 9, x"})
    assert eid(hass, entry, "switch", "output_9") is None
    switch = eid(hass, entry, "switch", "output_3")
    assert hass.states.get(switch).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert fake.sent[-1] == ("output", 3, True, "1234")
    await hass.async_block_till_done()
    assert hass.states.get(switch).state == "on"


async def test_config_flow_offers_found_panel(hass: HomeAssistant, no_network_search) -> None:
    panel = parse_discovery(REPLY) | {"host": "192.0.2.70"}
    no_network_search.return_value = [panel]
    fake = FakeClient("x")
    with patch("custom_components.alphavision.config_flow.AlphaVisionClient", return_value=fake), patch(
        "custom_components.alphavision.AlphaVisionClient", return_value=fake
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        assert result["step_id"] == "pick"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"panel": panel["mac"]})
        assert result["step_id"] == "manual"
        host = next(k for k in result["data_schema"].schema if str(k) == "host")
        assert host.default() == "192.0.2.70"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"name": "Alarm panel", "host": "192.0.2.70", "port": 6502}
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert result["result"].unique_id == "94:31:9b:00:00:01"


async def test_config_flow_hides_configured_panel(hass: HomeAssistant, no_network_search) -> None:
    MockConfigEntry(domain=DOMAIN, data={**DATA, "host": "192.0.2.70"}, unique_id="192.0.2.70:6502").add_to_hass(hass)
    no_network_search.return_value = [parse_discovery(REPLY) | {"host": "192.0.2.70"}]
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["step_id"] == "manual"


async def test_restore_with_other_name_clears_single_fault(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    fake.events.append({"id": 31, "device_name": "AVML", "sections": []})
    await coordinator.async_refresh()
    fake.events.append({"id": 32, "device_name": "CENTRALE", "sections": []})
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(eid(hass, entry, "binary_sensor", "fault_battery")).state == "off"
