"""The notification blueprints, run as Home Assistant runs them."""
from __future__ import annotations

import asyncio
import shutil
from datetime import timedelta
from pathlib import Path

from homeassistant.core import Context, HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

FOLDER = Path(__file__).parent.parent / "blueprints/automation/alphavision"


async def _settle() -> None:
    """Let the automation run until it waits; block_till_done would wait out its timeout."""
    for _ in range(300):  # no real sleep: some tests freeze the clock
        await asyncio.sleep(0)


def _copy(hass: HomeAssistant, name: str) -> None:
    target = Path(hass.config.path("blueprints/automation/alphavision"))
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(FOLDER / name, target / name)


async def _alarm(hass: HomeAssistant, **extra):
    _copy(hass, "alarm_notification.yaml")
    hass.states.async_set("alarm_control_panel.whole", "disarmed")
    hass.states.async_set("binary_sensor.smoke_studio", "off", {"friendly_name": "ROOK STUDIO"})
    hass.states.async_set("binary_sensor.panic", "off", {"friendly_name": "PANIEK"})
    hass.states.async_set("person.arnold", "home", {"friendly_name": "Arnold", "user_id": "u-arnold"})
    phone = async_mock_service(hass, "notify", "mobile_app_test")
    extra_phone = async_mock_service(hass, "notify", "mobile_app_extra")
    disarm = async_mock_service(hass, "alarm_control_panel", "alarm_disarm")
    inputs = {
        "alarm_panels": ["alarm_control_panel.whole"],
        "fire_sensors": ["binary_sensor.smoke_studio"],
        "panic_sensors": ["binary_sensor.panic"],
        "disarm_panel": "alarm_control_panel.whole",
        "notify_services": ["notify.mobile_app_test"],
        **extra,
    }
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "alarm_phone", "alias": "Alarm phone",
        "use_blueprint": {"path": "alphavision/alarm_notification.yaml", "input": inputs},
    }})
    await hass.async_block_till_done()
    return phone, extra_phone, disarm


def _press(hass: HomeAssistant, action: str, **data) -> None:
    hass.bus.async_fire("mobile_app_notification_action", {"action": action, **data},
                        context=Context(user_id="u-arnold"))


async def test_intrusion_buttons_accept_and_disarm(hass: HomeAssistant) -> None:
    phone, _, disarm = await _alarm(hass)
    hass.states.async_set("alarm_control_panel.whole", "triggered", {"friendly_name": "Whole system"})
    await _settle()
    sent = phone[0].data
    assert sent["title"] == "INTRUSION ALARM" and sent["message"] == "Whole system"
    assert sent["data"]["push"]["sound"]["critical"] == 1
    assert sent["data"]["channel"] == "alarm_stream"
    accept, decline, call = sent["data"]["actions"]
    assert "on it" in accept["title"] and "can't" in decline["title"]
    assert call["action"] == "URI" and call["uri"] == "tel:112"

    _press(hass, accept["action"])
    await _settle()
    messages = [c.data["message"] for c in phone]
    assert "clear_notification" in messages
    info = phone[-1].data
    assert info["message"].startswith("Arnold is on it.")
    disarm_button, call2 = info["data"]["actions"]
    assert disarm_button["behavior"] == "textInput" and call2["uri"] == "tel:112"

    _press(hass, disarm_button["action"], reply_text="1234")
    await _settle()
    assert str(disarm[0].data["code"]) == "1234"
    hass.states.async_set("alarm_control_panel.whole", "disarmed")
    await _settle()
    assert phone[-1].data["message"] == "The alarm is over."


async def test_decline_tells_the_others(hass: HomeAssistant) -> None:
    phone, _, _ = await _alarm(hass)
    hass.states.async_set("alarm_control_panel.whole", "triggered", {"friendly_name": "Whole system"})
    await _settle()
    _press(hass, phone[0].data["data"]["actions"][1]["action"])
    await _settle()
    messages = [c.data["message"] for c in phone]
    assert messages[-1] == "Arnold can't respond."  # and no new alarm to that phone straight away


async def test_no_response_goes_to_extra_phones_once(hass: HomeAssistant, freezer) -> None:
    phone, extra_phone, _ = await _alarm(
        hass, escalation_services=["notify.mobile_app_extra"], no_response_minutes=1, repeat_minutes=1,
    )
    hass.states.async_set("alarm_control_panel.whole", "triggered", {"friendly_name": "Whole system"})
    await _settle()
    assert not extra_phone
    for _ in range(3):
        freezer.tick(timedelta(minutes=1, seconds=5))
        async_fire_time_changed(hass)
        await _settle()
    assert len(extra_phone) == 1
    assert extra_phone[0].data["title"] == "NO RESPONSE TO ALARM"
    assert "Whole system" in extra_phone[0].data["message"]


async def test_fire_with_section_from_event_and_own_sound(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.last_event", "x")
    phone, _, _ = await _alarm(hass, last_event_sensor="sensor.last_event", sound_fire="fire.caf",
                               channel_fire="fire_channel")
    hass.states.async_set("sensor.last_event", "BRAND", {"zone_name": "ROOK STUDIO", "sections": [1]})
    hass.states.async_set("binary_sensor.smoke_studio", "on", {"friendly_name": "ROOK STUDIO"})
    await _settle()
    sent = phone[0].data
    assert sent["title"] == "FIRE ALARM"
    assert sent["message"] == "ROOK STUDIO · Section 1"
    assert sent["data"]["push"]["sound"]["name"] == "fire.caf"
    assert sent["data"]["channel"] == "fire_channel"
    hass.states.async_set("binary_sensor.smoke_studio", "off", {"friendly_name": "ROOK STUDIO"})
    await _settle()
    assert phone[-1].data["message"] == "The alarm is over."


async def test_panic_title(hass: HomeAssistant) -> None:
    phone, _, _ = await _alarm(hass)
    hass.states.async_set("binary_sensor.panic", "on", {"friendly_name": "PANIEK"})
    await _settle()
    assert phone[0].data["title"] == "PANIC ALARM" and phone[0].data["message"] == "PANIEK"


async def _faults(hass: HomeAssistant, **extra):
    _copy(hass, "fault_notification.yaml")
    hass.states.async_set("binary_sensor.hal_tamper", "off", {"friendly_name": "PIR HAL Tamper"})
    hass.states.async_set("binary_sensor.battery", "off", {"friendly_name": "Accu centrale"})
    hass.states.async_set("alarm_control_panel.whole", "disarmed", {"friendly_name": "Whole system"})
    phone = async_mock_service(hass, "notify", "mobile_app_test")
    installer = async_mock_service(hass, "notify", "installer")
    inputs = {
        "tamper_sensors": ["binary_sensor.hal_tamper"],
        "fault_sensors": ["binary_sensor.battery"],
        "connection_entity": ["alarm_control_panel.whole"],
        "notify_services": ["notify.mobile_app_test"],
        "installer_services": ["notify.installer"],
        **extra,
    }
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "faults", "alias": "Faults",
        "use_blueprint": {"path": "alphavision/fault_notification.yaml", "input": inputs},
    }})
    await hass.async_block_till_done()
    return phone, installer


async def test_sabotage_and_fault_reach_phone_and_installer(hass: HomeAssistant) -> None:
    phone, installer = await _faults(hass)
    hass.states.async_set("binary_sensor.hal_tamper", "on", {"friendly_name": "PIR HAL Tamper"})
    await _settle()
    assert phone[0].data["title"] == "SABOTAGE" and phone[0].data["message"] == "PIR HAL Tamper"
    assert phone[0].data["data"]["channel"] == "AlphaVision sabotage"
    assert phone[0].data["data"]["push"]["interruption-level"] == "time-sensitive"
    assert installer[0].data["title"] == "SABOTAGE"
    hass.states.async_set("binary_sensor.hal_tamper", "off", {"friendly_name": "PIR HAL Tamper"})
    hass.states.async_set("binary_sensor.battery", "on", {"friendly_name": "Accu centrale"})
    await _settle()
    titles = [(c.data["title"], c.data["message"]) for c in phone]
    assert ("SABOTAGE", "In order again: PIR HAL Tamper") in titles
    assert ("FAULT", "Accu centrale") in titles


async def test_connection_lost_and_back(hass: HomeAssistant, freezer) -> None:
    phone, installer = await _faults(hass)
    hass.states.async_set("alarm_control_panel.whole", "unavailable")
    await _settle()
    assert not phone
    freezer.tick(timedelta(minutes=3, seconds=5))
    async_fire_time_changed(hass)
    await _settle()
    assert phone[0].data["message"] == "No connection with the alarm panel."
    assert installer[0].data["message"] == "No connection with the alarm panel."
    freezer.tick(timedelta(minutes=1))
    hass.states.async_set("alarm_control_panel.whole", "disarmed", {"friendly_name": "Whole system"})
    await _settle()
    assert phone[-1].data["message"] == "Connection with the alarm panel restored."


async def test_short_interruption_is_not_reported(hass: HomeAssistant, freezer) -> None:
    phone, _ = await _faults(hass)
    hass.states.async_set("alarm_control_panel.whole", "unavailable")
    freezer.tick(timedelta(seconds=30))
    hass.states.async_set("alarm_control_panel.whole", "disarmed", {"friendly_name": "Whole system"})
    await _settle()
    assert not phone


async def test_arming_only_to_phones_when_chosen(hass: HomeAssistant) -> None:
    phone, installer = await _faults(hass, arm_panels=["alarm_control_panel.whole"])
    hass.states.async_set("alarm_control_panel.whole", "armed_away", {"friendly_name": "Whole system"})
    await _settle()
    assert phone[0].data["message"] == "Armed: Whole system"
    assert not installer


async def test_empty_inputs_are_allowed(hass: HomeAssistant) -> None:
    _copy(hass, "fault_notification.yaml")
    async_mock_service(hass, "notify", "mobile_app_test")
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "faults_min", "alias": "Faults min",
        "use_blueprint": {"path": "alphavision/fault_notification.yaml",
                          "input": {"notify_services": ["notify.mobile_app_test"]}},
    }})
    await hass.async_block_till_done()
    assert hass.states.get("automation.faults_min").state == "on"



async def test_fault_from_unknown_reported_but_not_after_reload(hass: HomeAssistant) -> None:
    """The panel's fault sensors start unknown: unknown → on is reported, unavailable → on is not."""
    phone, _ = await _faults(hass)
    hass.states.async_set("binary_sensor.battery", "unknown", {"friendly_name": "Accu centrale"})
    await _settle()
    hass.states.async_set("binary_sensor.battery", "on", {"friendly_name": "Accu centrale"})
    await _settle()
    assert [c.data["title"] for c in phone] == ["FAULT"]
    hass.states.async_set("binary_sensor.battery", "unavailable", {"friendly_name": "Accu centrale"})
    await _settle()
    hass.states.async_set("binary_sensor.battery", "on", {"friendly_name": "Accu centrale"})
    await _settle()
    assert [c.data["title"] for c in phone] == ["FAULT"]


async def _schedule(hass: HomeAssistant, freezer, start: str, **extra):
    """Schedule blueprint with arm at 22:00, on a Monday (2026-12-14)."""
    freezer.move_to(f"2026-12-14 {start}+01:00")
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    _copy(hass, "schedule_arming.yaml")
    hass.states.async_set("alarm_control_panel.whole", "disarmed", {"friendly_name": "Whole system"})
    hass.states.async_set("person.arnold", "not_home", {"friendly_name": "Arnold"})
    phone = async_mock_service(hass, "notify", "mobile_app_test")
    arm = async_mock_service(hass, "alarm_control_panel", "alarm_arm_away")
    disarm = async_mock_service(hass, "alarm_control_panel", "alarm_disarm")
    inputs = {
        "alarm_panel": "alarm_control_panel.whole",
        "arm_time": "22:00:00",
        "notify_services": ["notify.mobile_app_test"],
        "skip_when_home": ["person.arnold"],
        **extra,
    }
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "schedule", "alias": "Schedule",
        "use_blueprint": {"path": "alphavision/schedule_arming.yaml", "input": inputs},
    }})
    await hass.async_block_till_done()
    return phone, arm, disarm


async def _stop(hass: HomeAssistant) -> None:
    """Detach the triggers, so no time listener outlives the test."""
    await hass.services.async_call("automation", "turn_off", {"entity_id": "automation.schedule"}, blocking=True)


async def _to(hass, freezer, hhmm: str) -> None:
    freezer.move_to(f"2026-12-14 {hhmm}:00+01:00")
    async_fire_time_changed(hass)
    await _settle()


async def test_schedule_warns_then_arms(hass: HomeAssistant, freezer) -> None:
    phone, arm, _ = await _schedule(hass, freezer, "21:50:00")
    await _to(hass, freezer, "21:55")
    assert [c.data["title"] for c in phone] == ["ARMING SOON"]
    await _to(hass, freezer, "22:00")
    assert arm and arm[0].data["entity_id"] in (["alarm_control_panel.whole"], "alarm_control_panel.whole")
    hass.states.async_set("alarm_control_panel.whole", "armed_away", {"friendly_name": "Whole system"})
    await _settle()
    assert [c.data["title"] for c in phone] == ["ARMING SOON"]
    await _stop(hass)

async def test_schedule_tells_when_not_armed(hass: HomeAssistant, freezer) -> None:
    phone, arm, _ = await _schedule(hass, freezer, "21:58:00", check_seconds=30)
    await _to(hass, freezer, "22:00")
    assert arm
    freezer.tick(timedelta(seconds=35))
    async_fire_time_changed(hass)
    await _settle()
    assert phone[-1].data["title"] == "NOT ARMED" and "did not arm" in phone[-1].data["message"]
    await _stop(hass)

async def test_schedule_skips_when_someone_home(hass: HomeAssistant, freezer) -> None:
    phone, arm, _ = await _schedule(hass, freezer, "21:58:00")
    hass.states.async_set("person.arnold", "home", {"friendly_name": "Arnold"})
    await _to(hass, freezer, "22:00")
    assert not arm
    assert phone[-1].data["title"] == "NOT ARMED" and "Arnold" in phone[-1].data["message"]
    await _stop(hass)

async def test_schedule_not_on_other_days(hass: HomeAssistant, freezer) -> None:
    _, arm, _ = await _schedule(hass, freezer, "21:58:00", weekdays=["sat", "sun"])
    await _to(hass, freezer, "22:00")
    assert not arm
    await _stop(hass)

async def test_schedule_disarm_never_during_alarm(hass: HomeAssistant, freezer) -> None:
    _, _, disarm = await _schedule(hass, freezer, "06:58:00", disarm_enabled=True, disarm_time="07:00:00")
    hass.states.async_set("alarm_control_panel.whole", "triggered", {"friendly_name": "Whole system"})
    await _to(hass, freezer, "07:00")
    assert not disarm
    hass.states.async_set("alarm_control_panel.whole", "armed_away", {"friendly_name": "Whole system"})
    freezer.move_to("2026-12-15 07:00:00+01:00")
    async_fire_time_changed(hass)
    await _settle()
    assert len(disarm) == 1
    await _stop(hass)


async def test_phone_picked_from_list(hass: HomeAssistant) -> None:
    """A phone chosen in the list gets its mobile app notify action, also beside a typed one."""
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="mobile_app", title="Arnold iPhone")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", "abc")}, name="Arnold iPhone")
    picked = async_mock_service(hass, "notify", "mobile_app_arnold_iphone")
    phone, _, _ = await _alarm(hass, phone_devices=[device.id])
    hass.states.async_set("alarm_control_panel.whole", "triggered", {"friendly_name": "Whole system"})
    await _settle()
    assert picked and picked[0].data["title"] == "INTRUSION ALARM"
    assert phone and phone[0].data["title"] == "INTRUSION ALARM"


async def test_schedule_phone_from_list_only(hass: HomeAssistant, freezer) -> None:
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="mobile_app", title="010-010")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", "x")}, name="010-010")
    picked = async_mock_service(hass, "notify", "mobile_app_010_010")
    phone, _, _ = await _schedule(hass, freezer, "21:50:00", notify_services=[], phone_devices=[device.id])
    await _to(hass, freezer, "21:55")
    assert [c.data["title"] for c in picked] == ["ARMING SOON"]
    assert not phone
    await _stop(hass)
