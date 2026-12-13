# Alphatronics AlphaVision for Home Assistant

<img src="custom_components/alphavision/brand/icon.png" alt="Alphatronics" width="96" align="right">

*English · [Nederlands](README.nl.md) · [Español](README.es.md) · [Deutsch](README.de.md)*

Arm, disarm and watch an **Alphatronics AlphaVision ML** alarm panel from Home Assistant, over the panel's own
generic interface on your local network. The **AlphaVision XL** uses the same interface and should work too, but has
not been tested yet (see [COMPATIBILITY.md](COMPATIBILITY.md)).

**Status:** version 3.1.0 runs on a real AlphaVision ML (firmware 5.08): sections, zones, fire detectors and the walk
test are seen live. Arming and disarming from Home Assistant have been tested against a simulated panel only.

> Independent community project, **not affiliated with or endorsed by Alphatronics**. Use at your own risk; not
> certified for professional or insured security use. Brand names belong to their owners. Read
> [DISCLAIMER.md](DISCLAIMER.md) before use.

This is a fork of [andy911850/homeassistant-alphatronic-ml](https://github.com/andy911850/homeassistant-alphatronic-ml),
itself based on the UNii integration by unii-security. See [CREDITS.md](CREDITS.md) for what changed.

## What it does

- **Alarm panels:** one per section, plus *Whole system* with **Away** (all sections) and **Home / Night** (the
  sections you choose, for example the ground floor only). Sections and their names are read from the panel.
- **Zones:** every zone is a sensor (door, window, smoke or motion), also while the system is disarmed: use your
  door contacts and motion detectors for lights and automations. Each zone is its own device, linked to the panel:
  a zone whose name starts with a room number ("0.08 PIR KITCHEN") goes into the area with that number ("0.08 -
  Kitchen"). In its own room the zone is named without the number ("PIR KITCHEN"), because Home Assistant already
  shows the area. Tamper and masking are separate diagnostic sensors, with a repair notice while a detector is
  tampered.
- **Fire and intrusion apart:** *Fire alarm* and *Intrusion alarm* sensors, so you can give each its own lights and
  voice messages (examples in [examples/automations.yaml](examples/automations.yaml)).
- **Ready to arm** per section: see whether a door or window is still open before you arm.
- **Live:** changes and panel events arrive within a second or two. Every event is also fired on the Home
  Assistant bus as `alphavision_event` and shown in *Last event*.
- **Walk test:** switch it on, walk past every detector, and see which zones did and did not detect. Sends nothing to
  the panel, so no siren.
- **Who did it:** the alarm panels show who last armed or disarmed (from the panel's events).
- **Optional:** ask for a code when arming and/or disarming (separately; off by default), bypass switches (off by
  default, never for fire zones), clear alarm memory (experimental).
- **Notices:** a repair notice when the panel is busy (another connection open) or unreachable; Home Assistant asks for
  the key again if the panel no longer accepts it.
- **Alarm on your phone:** a blueprint for a critical push notification with sound and two clear buttons (see
  below).
- **Virtual keypad:** a ready-made dashboard in [examples/dashboard-keypad.yaml](examples/dashboard-keypad.yaml), for
  example for a wall tablet in a room without a keypad.
- **Languages:** English, Dutch, Spanish and German; Home Assistant follows the user's language. Zone names appear as
  programmed in the panel.

What it does **not** do: read the panel's history (only live events from the moment of connection), mirror the
keypad display, sound the siren, or change the panel's programming.

## Before you start: on the panel

The installer (or you, with installer access) enables the generic interface in the panel programming:

1. **Generic interface:** on, **TCP**, encryption **Basic**, port **6502** (default), a key of up to 16 characters.
2. A **user code** that may arm and disarm the sections you want to control from Home Assistant. Use a separate
   user for Home Assistant, so the panel's log shows what came from Home Assistant.
3. A fixed IP address for the panel (DHCP reservation or static).

The panel accepts **one connection at a time**. While Home Assistant is connected, the installer software cannot
connect: disable the integration (*⋮ › Disable*) before servicing, and enable it again afterwards.

## Install with HACS

[![Open your Home Assistant and show this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Virki-Workspace&repository=ha-alphavision&category=integration)

1. In Home Assistant open **HACS**, then **⋮ › Custom repositories**.
2. Paste `https://github.com/Virki-Workspace/ha-alphavision`, type **Integration**, **Add**.
3. Search for **Alphatronics AlphaVision**, open it and choose **Download**. Restart Home Assistant.
4. *Settings › Devices & services › Add integration*, search **Alphatronics AlphaVision**, enter the panel's address,
   port, key and (optionally) the user code.

**Updates** appear under *Settings › Updates*. Restart Home Assistant after an update.

Coming from the `unii` integration? Remove it first; this integration uses its own domain (`alphavision`) and
does not take over the old entities.

## Options

*Settings › Devices & services › Alphatronics AlphaVision › Configure*

| Option | What it does |
|---|---|
| Panel user code | Stored code for one-click arm/disarm. Leave empty to keep the stored value. |
| Encryption key | Change the key. Leave empty to keep it. |
| Ask for a code when arming / disarming | Separately. A typed code is checked by the panel itself. Recommended for disarming on a wall tablet. |
| Sections for Home and Night | Comma-separated, for example `1`. |
| Section names | Only if the panel gives none, for example `1=House, 2=Garage`. |
| Fire zone types | Zone type numbers that are fire zones (see a zone's `sensor_type` attribute). Zones with smoke or fire in their name always count. |
| Show bypass switches | Off by default. Never shown for fire zones. |

## Alarm on your phone

[![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https://raw.githubusercontent.com/Virki-Workspace/ha-alphavision/main/blueprints/automation/alphavision/alarm_notification.yaml)

The blueprint [alarm_notification.yaml](blueprints/automation/alphavision/alarm_notification.yaml) sends a critical
push notification to the phones you choose (Home Assistant app on iPhone or Android) as soon as a section goes into
alarm or a smoke detector reports fire. It sounds through silent mode and Do Not Disturb, says *fire* or *intrusion*
and where, and comes back every few minutes until the alarm is over. Then it says so.

| Button | What it does |
|---|---|
| 🔓 **Disarm alarm (code)** | You type your user code; the panel you chose (usually *Whole system*) is disarmed. On iPhone the phone must be unlocked. A wrong code: the alarm goes on and so do the notifications. |
| 🔕 **Quiet for 15 min (siren keeps going)** | Stops these notifications for 15 minutes; if the alarm is still on after that, they start again. It does **not** silence the siren: the generic interface has no command for that, only disarming does. |

The phone shows the buttons when you press and hold (iPhone) or expand (Android) the notification; their size is up
to the phone, so the texts say exactly what they do. All texts can be changed, for example into Dutch. On iPhone,
allow *Critical Alerts* once for the Home Assistant app (*Settings › Notifications › Home Assistant*).

## Good to know

- Without a stored user code, Home Assistant always asks for a code.
- Testing: arm and disarm within the exit delay, and warn your monitoring centre first. The walk test is safe.
- A panic button is not possible over this interface. With a relay (for example a smart relay) on a free input
  programmed as a 24-hour panic zone, Home Assistant can still raise a real alarm.
- Diagnostics (*⋮ › Download diagnostics*) leave out codes, key and address.

More: how the interface works in [PROTOCOL.md](PROTOCOL.md), development in [DEVELOPERS.md](DEVELOPERS.md),
changes in [CHANGELOG.md](CHANGELOG.md). Product information and firmware updates: on the
[Alphatronics website](https://www.alphatronics.nl/), through your installer.
