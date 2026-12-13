"""The alarm notification blueprint, run as Home Assistant runs it."""
from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_mock_service

BLUEPRINT = Path(__file__).parent.parent / "blueprints/automation/alphavision/alarm_notification.yaml"


async def _settle() -> None:
    """Let the automation run until it waits; block_till_done would wait out its timeout."""
    for _ in range(20):
        await asyncio.sleep(0.01)


async def _automation(hass: HomeAssistant):
    target = Path(hass.config.path("blueprints/automation/alphavision"))
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, target / BLUEPRINT.name)
    hass.states.async_set("alarm_control_panel.whole", "disarmed")
    hass.states.async_set("binary_sensor.smoke_hall", "off", {"friendly_name": "ROOK HAL"})
    phone = async_mock_service(hass, "notify", "mobile_app_test")
    disarm = async_mock_service(hass, "alarm_control_panel", "alarm_disarm")
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "alarm_phone",
        "alias": "Alarm phone",
        "use_blueprint": {
            "path": "alphavision/alarm_notification.yaml",
            "input": {
                "alarm_panels": ["alarm_control_panel.whole"],
                "fire_sensors": ["binary_sensor.smoke_hall"],
                "disarm_panel": "alarm_control_panel.whole",
                "notify_services": ["notify.mobile_app_test"],
            },
        },
    }})
    await hass.async_block_till_done()
    return phone, disarm


async def test_intrusion_notifies_and_disarms_with_typed_code(hass: HomeAssistant) -> None:
    phone, disarm = await _automation(hass)
    hass.states.async_set("alarm_control_panel.whole", "triggered", {"friendly_name": "Whole system"})
    await _settle()
    sent = phone[0].data
    assert sent["title"] == "INTRUSION ALARM" and sent["message"] == "Whole system"
    assert sent["data"]["push"]["sound"]["critical"] == 1
    assert sent["data"]["channel"] == "alarm_stream"
    buttons = sent["data"]["actions"]
    assert buttons[0]["behavior"] == "textInput" and "Disarm" in buttons[0]["title"]
    assert "Quiet" in buttons[1]["title"]
    # the button on the phone: Home Assistant fires this event with the typed code
    hass.bus.async_fire("mobile_app_notification_action", {"action": buttons[0]["action"], "reply_text": "1234"})
    await _settle()
    assert str(disarm[0].data["code"]) == "1234"  # the disarm action takes the code as text
    assert disarm[0].data["entity_id"] in (["alarm_control_panel.whole"], "alarm_control_panel.whole")
    hass.states.async_set("alarm_control_panel.whole", "disarmed")  # as the panel would after the code
    await _settle()
    assert phone[-1].data["message"] == "The alarm is over."


async def test_fire_title_and_alarm_over(hass: HomeAssistant) -> None:
    phone, _ = await _automation(hass)
    hass.states.async_set("binary_sensor.smoke_hall", "on", {"friendly_name": "ROOK HAL"})
    await _settle()
    assert phone[0].data["title"] == "FIRE ALARM" and phone[0].data["message"] == "ROOK HAL"
    hass.states.async_set("binary_sensor.smoke_hall", "off", {"friendly_name": "ROOK HAL"})
    await _settle()
    assert [c.data["message"] for c in phone[1:]] == ["clear_notification", "The alarm is over."]
