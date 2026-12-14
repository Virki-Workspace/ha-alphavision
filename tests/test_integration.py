"""End-to-end tests against a fake panel."""
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.alphavision.const import DOMAIN

from .conftest import FakeClient, section_records

DATA = {"host": "192.0.2.10", "port": 6502, "shared_key": "testkey", "user_code": "1234"}


async def _setup(hass: HomeAssistant, options=None):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, options=options or {}, title="Alarm panel")
    entry.add_to_hass(hass)
    fake = FakeClient("x")
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, fake


def device(hass, entry, identifier):
    """Look a device up; Home Assistant before 2026.10 has no per-entry lookup."""
    devices = dr.async_get(hass)
    if hasattr(devices, "async_get_device_by_identifier"):
        return devices.async_get_device_by_identifier((DOMAIN, identifier), entry.entry_id)
    return devices.async_get_device(identifiers={(DOMAIN, identifier)})


def zone_id(hass, entry, platform, key):
    """Entity id of a zone entity, found by its unique id (key such as input_1_tamper)."""
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


async def test_entities_and_states(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    assert hass.states.get("alarm_control_panel.alarm_panel_huis").state == "disarmed"
    assert hass.states.get("alarm_control_panel.alarm_panel_whole_system").state == "disarmed"
    # ready to arm is off by default (the ML does not report it)
    ready = er.async_get(hass).async_get("binary_sensor.alarm_panel_huis_ready_to_arm")
    assert ready.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    # faults and clear alarm memory stay out of the area and security views
    assert er.async_get(hass).async_get("binary_sensor.alarm_panel_mains_failure").entity_category == "diagnostic"
    assert er.async_get(hass).async_get("button.alarm_panel_clear_alarm_memory").entity_category == "config"
    assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_1")).attributes["device_class"] == "door"
    assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_3")).attributes["device_class"] == "smoke"
    assert hass.states.get("binary_sensor.alarm_panel_fire_alarm").state == "off"
    # no bypass switches unless enabled
    assert zone_id(hass, entry, "switch", "input_1_bypass") is None
    assert hass.states.get("switch.alarm_panel_walk_test").state == "off"


async def test_home_arms_only_home_sections(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    await hass.services.async_call(
        "alarm_control_panel", "alarm_arm_home",
        {"entity_id": "alarm_control_panel.alarm_panel_whole_system"}, blocking=True,
    )
    assert fake.sent[-1] == ("arm", [1], "1234")
    await hass.async_block_till_done()
    assert hass.states.get("alarm_control_panel.alarm_panel_whole_system").state == "armed_home"
    await hass.services.async_call(
        "alarm_control_panel", "alarm_arm_away",
        {"entity_id": "alarm_control_panel.alarm_panel_whole_system"}, blocking=True,
    )
    assert fake.sent[-1] == ("arm", [1, 2], "1234")


async def test_code_required_for_disarm_only(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass, {"require_code_disarm": True})
    state = hass.states.get("alarm_control_panel.alarm_panel_huis")
    assert state.attributes["code_format"] == "number"
    assert state.attributes["code_arm_required"] is False
    # arm without code works
    await hass.services.async_call(
        "alarm_control_panel", "alarm_arm_away",
        {"entity_id": "alarm_control_panel.alarm_panel_huis"}, blocking=True,
    )
    # disarm without code is refused by HA
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "alarm_control_panel", "alarm_disarm",
            {"entity_id": "alarm_control_panel.alarm_panel_huis"}, blocking=True,
        )
    await hass.services.async_call(
        "alarm_control_panel", "alarm_disarm",
        {"entity_id": "alarm_control_panel.alarm_panel_huis", "code": "5678"}, blocking=True,
    )
    assert fake.sent[-1] == ("disarm", [1], "5678")


async def test_walk_test_and_fire(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    walk_events = []
    hass.bus.async_listen(f"{DOMAIN}_walk_test", lambda e: walk_events.append(e.data))
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.alarm_panel_walk_test"}, blocking=True)
    fake.zones[3 + 2 * 2] = 0x01  # zone 3 (smoke) detects
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    walk = hass.states.get("sensor.alarm_panel_walk_test_zones_seen")
    assert walk.state == "1"
    assert walk.attributes["not_tested"] == ["0.01 DEUR VOOR", "0.02 PIR HAL"]
    assert walk.attributes["last_zone"] == "1.01 ROOK OVERLOOP"
    assert walk_events and walk_events[0]["zone_name"] == "1.01 ROOK OVERLOOP"
    assert walk_events[0]["tested"] == 1 and walk_events[0]["total"] == 3
    assert hass.states.get("binary_sensor.alarm_panel_fire_alarm").state == "on"


async def test_bypass_never_for_fire_zone(hass: HomeAssistant) -> None:
    entry, _ = await _setup(hass, {"enable_bypass": True})
    assert zone_id(hass, entry, "switch", "input_1_bypass") is not None
    assert zone_id(hass, entry, "switch", "input_3_bypass") is None


async def test_events_fire_on_bus(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    seen = []
    hass.bus.async_listen(f"{DOMAIN}_event", lambda e: seen.append(e.data))
    fake.events.append({"id": 1, "description": "INBRAAK", "sections": [2]})
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert seen and seen[0]["id"] == 1
    assert hass.states.get("binary_sensor.alarm_panel_intrusion_alarm").state == "on"
    assert hass.states.get("alarm_control_panel.alarm_panel_garage").state == "triggered"
    assert hass.states.get("sensor.alarm_panel_last_event").state == "INBRAAK"


async def test_zone_change_while_disarmed_is_live(hass: HomeAssistant) -> None:
    """A door contact reports within seconds, also when nothing is armed."""
    import asyncio

    with patch("custom_components.alphavision.coordinator.LISTEN_INTERVAL", 0.01), patch(
        "custom_components.alphavision.coordinator.ZONE_REFRESH", 0.02
    ):
        entry, fake = await _setup(hass)
        assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_1")).state == "off"
        fake.zones[3] = 0x01  # zone 1 (door) opens, system disarmed
        for _ in range(50):
            await asyncio.sleep(0.02)
            await hass.async_block_till_done()
            if hass.states.get(zone_id(hass, entry, "binary_sensor", "input_1")).state == "on":
                break
        assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_1")).state == "on"
        assert hass.states.get("alarm_control_panel.alarm_panel_huis").state == "disarmed"


async def test_zones_are_devices_in_their_room(hass: HomeAssistant) -> None:
    """Each zone is a device linked to the panel, placed in the room with its number."""
    hal = ar.async_get(hass).async_create("0.02 - Hal")
    ar.async_get(hass).async_create("0.1 - Elsewhere")  # 0.1 is not 0.01
    ar.async_get(hass).async_create("0.02a - Meter cabinet")  # 0.02a is not 0.02
    entry, _ = await _setup(hass)
    devices = dr.async_get(hass)
    panel = device(hass, entry, entry.entry_id)
    hall = device(hass, entry, f"{entry.entry_id}_zone_2")
    door = device(hass, entry, f"{entry.entry_id}_zone_1")
    # in its own room the room number is left out, Home Assistant shows the area
    assert hall.name == "PIR HAL" and hall.via_device_id == panel.id
    assert hall.area_id == hal.id
    assert door.area_id is None  # no room 0.01
    assert door.name.startswith("0.01 ")  # so it keeps its full name
    # tamper and the zone itself belong to the zone device
    entities = er.async_get(hass)
    assert entities.async_get(zone_id(hass, entry, "binary_sensor", "input_2_tamper")).device_id == hall.id
    assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_2")).name == "PIR HAL"
    assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_2_tamper")).name == "PIR HAL Tamper"


async def test_area_chosen_by_user_is_kept(hass: HomeAssistant) -> None:
    hal = ar.async_get(hass).async_create("0.02 - Hal")
    other = ar.async_get(hass).async_create("Kelder")
    entry, _ = await _setup(hass)
    devices = dr.async_get(hass)
    hall = device(hass, entry, f"{entry.entry_id}_zone_2")
    devices.async_update_device(hall.id, area_id=other.id)
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=FakeClient("x")):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert devices.async_get(hall.id).area_id == other.id != hal.id
    assert devices.async_get(hall.id).name == "0.02 PIR HAL"  # not in its room: full name


async def test_tamper_raises_repair_notice(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    issue_id = f"zone_tamper_{entry.entry_id}_2"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    fake.zones[3 + 2 * 1] = 0x02  # zone 2 tamper
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_placeholders["zone"] == "0.02 PIR HAL"
    assert hass.states.get(zone_id(hass, entry, "binary_sensor", "input_2_tamper")).state == "on"
    fake.zones[3 + 2 * 1] = 0x00
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_section_names_from_options_win(hass: HomeAssistant) -> None:
    entry, _ = await _setup(hass, {"section_names": "2=Schuur"})
    assert hass.states.get("alarm_control_panel.alarm_panel_huis") is not None
    assert hass.states.get("alarm_control_panel.alarm_panel_schuur") is not None


async def test_unreadable_section_names_fall_back(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, title="Alarm panel")
    entry.add_to_hass(hass)
    fake = FakeClient("x")
    fake.section_names_raw = b"\x00\x01\x00\x07\x91\x02"  # no text
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get("alarm_control_panel.alarm_panel_section_1") is not None


async def test_config_flow_names_panel_in_language(hass: HomeAssistant) -> None:
    hass.config.language = "nl"
    fake = FakeClient("x")
    with patch("custom_components.alphavision.config_flow.AlphaVisionClient", return_value=fake), patch(
        "custom_components.alphavision.AlphaVisionClient", return_value=fake
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        name_field = next(k for k in result["data_schema"].schema if str(k) == "name")
        assert name_field.default() == "Alarmcentrale"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"name": "Alarmcentrale", "host": "192.0.2.11", "port": 6502}
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry" and result["title"] == "Alarmcentrale"
    assert "name" not in result["data"]


async def test_default_section_names_are_skipped(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, title="Alarm panel")
    entry.add_to_hass(hass)
    fake = FakeClient("x")
    fake.section_names_raw = section_records("HUIS", "SECTIE 2")
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get("alarm_control_panel.alarm_panel_huis") is not None
    assert hass.states.get("alarm_control_panel.alarm_panel_section_2") is not None


async def test_section_names_of_real_panel(hass: HomeAssistant) -> None:
    """The answer of the AlphaVision ML at Tuinlaan: default names only, so translated names stay."""
    raw = bytes.fromhex(
        "000153454354494520312020202020202020000153454354494520322020202020202020"
        "000053454354494520332020202020202020000053454354494520342020202020202020"
        "000053454354494520352020202020202020000053454354494520362020202020202020"
        "000053454354494520372020202020202020000053454354494520382020202020202020"
    )
    from custom_components.alphavision.coordinator import parse_section_names

    assert parse_section_names(raw, list(range(1, 9))) == {}
    assert parse_section_names(section_records("HUIS", "SECTIE 2", "SCHUUR"), [1, 2, 3]) == {1: "HUIS", 3: "SCHUUR"}
    assert parse_section_names(raw[:-1], [1]) == {}  # not whole records: not used


async def test_ready_to_arm_when_panel_reports_it(hass: HomeAssistant) -> None:
    """Panels that report ready (3) and not ready (4) fill the sensor in; disarmed (2) leaves it unknown."""
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, title="Alarm panel")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for key in ("section_1_ready", "section_2_ready"):
        registry.async_get_or_create("binary_sensor", DOMAIN, f"{entry.entry_id}_{key}", config_entry=entry)
    fake = FakeClient("x")
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    ids = [registry.async_get_entity_id("binary_sensor", DOMAIN, f"{entry.entry_id}_section_{n}_ready") for n in (1, 2)]
    assert hass.states.get(ids[0]).state == "on"  # section 1 reports ready
    assert hass.states.get(ids[1]).state == "unknown"  # section 2 reports only disarmed


async def test_sections_not_in_use_are_left_out(hass: HomeAssistant) -> None:
    """Sections the panel marks as not in use get no entities; old ones are removed."""
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, title="Alarm panel")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create("alarm_control_panel", DOMAIN, f"{entry.entry_id}_section_3", config_entry=entry)
    fake = FakeClient("x")
    fake.sections = {1: 2, 2: 2, 3: 2}
    fake.section_names_raw = section_records("HUIS", "GARAGE") + b"\x00\x00" + b"SECTIE 3".ljust(16)
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert registry.async_get(old.entity_id) is None
    assert registry.async_get_entity_id("binary_sensor", DOMAIN, f"{entry.entry_id}_section_3_ready") is None
    assert hass.states.get("alarm_control_panel.alarm_panel_huis") is not None
    # the whole system still holds every section
    assert hass.states.get("alarm_control_panel.alarm_panel_whole_system").attributes["sections"] == [1, 2, 3]


async def test_last_event_restored_after_restart(hass: HomeAssistant) -> None:
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache

    mock_restore_cache(hass, [State("sensor.alarm_panel_last_event", "INBRAAK", {"id": 1, "type": "alarm"})])
    entry, fake = await _setup(hass)
    state = hass.states.get("sensor.alarm_panel_last_event")
    assert state.state == "INBRAAK"
    assert state.attributes["id"] == 1


def _zone_block(*zones):
    """A zone arrangement answer: 3 bytes, then a record of 22 bytes per zone, each
    followed by the section byte (the first byte of the next record)."""
    out = bytearray(3)
    for name, section in zones:
        out += bytes([0, 1, 1]) + name.encode().ljust(16) + bytes(3)
    out += bytes(1)
    for i, (_name, section) in enumerate(zones):
        out[3 + (i + 1) * 22] = section
    return bytes(out)


def test_zone_block_sections() -> None:
    from custom_components.alphavision.client import parse_zone_block

    data = _zone_block(("0.10 PIR KANTOOR", 1), ("1.05 PIR GR SLPK", 2), ("1.04 PIR KL SLPK", 2), ("0.10 DEUR", 1))
    zones, count = parse_zone_block(1, data)
    assert count == 4
    assert {n: z["section"] for n, z in zones.items()} == {1: 1, 2: 2, 3: 2, 4: 1}
    assert zones[2]["name"] == "1.05 PIR GR SLPK"
    # a later block numbers on from 45
    zones, _ = parse_zone_block(2, data)
    assert min(zones) == 45


async def test_ready_to_arm_from_zones(hass: HomeAssistant) -> None:
    """The ML reports only disarmed: ready follows the zones of each section."""
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, title="Alarm panel")
    entry.add_to_hass(hass)
    fake = FakeClient("x")
    fake.sections = {1: 2, 2: 2}
    arrangement = {
        1: {"name": "0.01 DEUR VOOR", "sensor_type": 1, "reaction": 1, "section": 1},
        2: {"name": "1.02 PIR SLPK", "sensor_type": 2, "reaction": 2, "section": 2},
        3: {"name": "1.01 ROOK OVERLOOP", "sensor_type": 9, "reaction": 9, "section": 2},
    }

    async def get_input_arrangement():
        return {"inputs": arrangement}

    fake.get_input_arrangement = get_input_arrangement
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]
    huis, garage = "binary_sensor.alarm_panel_huis_ready_to_arm", "binary_sensor.alarm_panel_garage_ready_to_arm"
    assert hass.states.get(huis).state == "on"
    assert hass.states.get(garage).state == "on"
    fake.zones[3] = 0x01  # front door (section 1) opens
    fake.zones[3 + 2 * 2] = 0x01  # smoke (section 2) detects: does not count
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(huis).state == "off"
    assert hass.states.get(huis).attributes["open_zones"] == ["0.01 DEUR VOOR"]
    assert hass.states.get(garage).state == "on"
    fake.sections[1] = 1  # armed: ready means nothing
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(huis).state == "unknown"
