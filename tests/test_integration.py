"""End-to-end tests against a fake panel."""
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.alphavision.const import DOMAIN

from .conftest import FakeClient

DATA = {"host": "192.0.2.10", "port": 6502, "shared_key": "testkey", "user_code": "1234"}


async def _setup(hass: HomeAssistant, options=None):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, options=options or {}, title="Alarm panel")
    entry.add_to_hass(hass)
    fake = FakeClient("x")
    with patch("custom_components.alphavision.AlphaVisionClient", return_value=fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, fake


async def test_entities_and_states(hass: HomeAssistant) -> None:
    entry, fake = await _setup(hass)
    assert hass.states.get("alarm_control_panel.alarm_panel_section_1").state == "disarmed"
    assert hass.states.get("alarm_control_panel.alarm_panel_whole_system").state == "disarmed"
    assert hass.states.get("binary_sensor.alarm_panel_section_1_ready_to_arm").state == "on"
    assert hass.states.get("binary_sensor.alarm_panel_section_2_ready_to_arm").state == "off"
    assert hass.states.get("binary_sensor.alarm_panel_0_01_deur_voor").attributes["device_class"] == "door"
    assert hass.states.get("binary_sensor.alarm_panel_1_01_rook_overloop").attributes["device_class"] == "smoke"
    assert hass.states.get("binary_sensor.alarm_panel_fire_alarm").state == "off"
    # no bypass switches unless enabled
    assert hass.states.get("switch.alarm_panel_0_01_deur_voor_bypass") is None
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
    state = hass.states.get("alarm_control_panel.alarm_panel_section_1")
    assert state.attributes["code_format"] == "number"
    assert state.attributes["code_arm_required"] is False
    # arm without code works
    await hass.services.async_call(
        "alarm_control_panel", "alarm_arm_away",
        {"entity_id": "alarm_control_panel.alarm_panel_section_1"}, blocking=True,
    )
    # disarm without code is refused by HA
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "alarm_control_panel", "alarm_disarm",
            {"entity_id": "alarm_control_panel.alarm_panel_section_1"}, blocking=True,
        )
    await hass.services.async_call(
        "alarm_control_panel", "alarm_disarm",
        {"entity_id": "alarm_control_panel.alarm_panel_section_1", "code": "5678"}, blocking=True,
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
    await _setup(hass, {"enable_bypass": True})
    assert hass.states.get("switch.alarm_panel_0_01_deur_voor_bypass") is not None
    assert hass.states.get("switch.alarm_panel_1_01_rook_overloop_bypass") is None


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
    assert hass.states.get("alarm_control_panel.alarm_panel_section_2").state == "triggered"
    assert hass.states.get("sensor.alarm_panel_last_event").state == "INBRAAK"


async def test_zone_change_while_disarmed_is_live(hass: HomeAssistant) -> None:
    """A door contact reports within seconds, also when nothing is armed."""
    import asyncio

    with patch("custom_components.alphavision.coordinator.LISTEN_INTERVAL", 0.01), patch(
        "custom_components.alphavision.coordinator.ZONE_REFRESH", 0.02
    ):
        entry, fake = await _setup(hass)
        assert hass.states.get("binary_sensor.alarm_panel_0_01_deur_voor").state == "off"
        fake.zones[3] = 0x01  # zone 1 (door) opens, system disarmed
        for _ in range(50):
            await asyncio.sleep(0.02)
            await hass.async_block_till_done()
            if hass.states.get("binary_sensor.alarm_panel_0_01_deur_voor").state == "on":
                break
        assert hass.states.get("binary_sensor.alarm_panel_0_01_deur_voor").state == "on"
        assert hass.states.get("alarm_control_panel.alarm_panel_section_1").state == "disarmed"
