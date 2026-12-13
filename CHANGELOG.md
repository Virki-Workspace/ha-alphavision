# Changelog

## 3.1.0

**New**
- Each zone is its own device, linked to the panel. A new zone goes into the area whose name starts with the
  zone's room number ("0.08 PIR KEUKEN" into "0.08 - Keuken"); an area you choose later is kept. In its own room
  the zone is named without the number ("PIR KEUKEN"), as Home Assistant already shows the area
- Tamper and masking: a repair notice per detector while it lasts; the tamper sensor sits with its detector
- Section names read from the panel (default names such as "SECTIE 2" are skipped), or set in the options
- The panel gets a name in the Home Assistant language when added (for example *Alarmcentrale*)
- Blueprint *AlphaVision – alarm on your phone*: critical push notification with sound, repeated until the alarm is
  over, with a disarm button (typed code) and a quiet-for-15-minutes button
- Tested on a real AlphaVision ML (firmware 5.08): section names arrive as 18-byte records
- Raw device status sensor off by default; section names answer in the diagnostics

**Upgrading from 3.0.0:** entities keep their ids. To get ids that follow the new devices and areas, open each
entity's settings and use *Restore entity ID*, or remove and add the integration again.

## 3.0.0

New integration domain `alphavision`, based on andy911850's `unii` 2.0.6. Remove the old integration first.

**Fixed**
- All programmed sections are reported (the section status request now lists section numbers); unused sections are
  skipped; "ready" and "not ready" no longer show as unknown
- Events are parsed completely (text, user, zone, section mask) and acknowledged
- The bypass answer is no longer mistaken for a section state change
- Tamper and masking no longer show as motion
- No default user code; no codes in logs; secrets masked in forms; state kept per panel

**New**
- Sections read from the panel; *Whole system* with Away and Home/Night
- Optional code for arming and for disarming, separately (default off)
- Fire alarm, intrusion alarm, ready to arm per section, last event, walk test, who armed/disarmed
- Live updates: pushed changes within a second, zones every 2 s also when disarmed
- One device in Home Assistant; translated names and icons (English, Dutch, Spanish, German)
- Repair notices (panel busy or unreachable), key re-entry, reconfigure address, diagnostics
- Bypass switches opt-in and never for fire zones; clear alarm memory (experimental)
- Example keypad dashboard and automations; tests and validation workflow
