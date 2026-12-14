# Changelog

## 3.2.4

**New**
- *Ready to arm* per section also on the AlphaVision ML: the integration reads which section each zone belongs to and
  shows *on* when none of the section's zones is open. Fire zones and bypassed zones do not count. The open zones are
  listed in the attribute `open_zones`. While a section is armed the sensor shows *unknown*
- Each zone shows its section in the attribute `section`

## 3.2.3

**Changed**
- Only the sections the panel marks as in use get their own alarm panel. Entities of the other sections, made by
  earlier versions, are removed. *Whole system* still holds every section, as before
- *Ready to arm* is off by default and shows *unknown* unless the panel reports "ready" or "not ready". The
  AlphaVision ML reports only armed or disarmed, so the sensor was always off there
- The fault sensors sit with the device's diagnostics and *Clear alarm memory* with its settings, so the area and
  security views show only the alarm itself
- Each alarm mode has its own icon

**Fixed**
- *Last event* keeps the last event over a restart

**Diagnostics**
- The download holds the bytes of each zone record that are not understood yet, to learn which section a zone
  belongs to

## 3.2.2

**Changed**
- Blueprints: phones are picked from a list of the phones with the Home Assistant app, instead of typing their
  notify actions. Typed notify actions still work, for anything not in the list; automations made with 3.2.1 keep
  working unchanged

## 3.2.1

**Fixed**
- AlphaVision ML: firmware version, model and MAC address appear on the device again. The ML sends its equipment
  information in a different layout from the UNii; model and MAC address now come from the panel's answer to the
  network search
- A test no longer relies on the order in which Home Assistant delivers two events

## 3.2.0

**New**
- Alarm notification: buttons *I'm on it* and *I can't* (everyone hears who) and *Call 112*; after *I'm on it* the
  alarm notifications pause for 15 minutes and everyone gets a message with *Disarm alarm (code)*. The
  quiet-for-15-minutes button is replaced by *I'm on it*
- Alarm notification: a "no response" message when nobody responds within 5 minutes, also to extra phones
- Alarm notification: panic buttons as a third kind of alarm, each kind with its own sound and Android channel, and
  detector and section in the text from the panel's alarm event ("ROOK STUDIO · Section 1")
- New blueprint *AlphaVision – faults and sabotage on your phone*: sabotage, faults, lost connection with the panel
  and (optionally) arming and disarming, each with its own sound; sabotage, faults and the connection also to the
  installer
- Fault sensors from the panel's events: mains failure, panel battery, panel tamper, device battery low, device
  mains failure, device tamper, wireless device missing, radio jamming, communication fault, smoke detector needs
  cleaning, mySmartControl connection lost. *Unknown* until the first event; the last state comes back after a
  restart. Each panel event on the bus now also carries a `type` (for example `mains_failure`) and a `category`
- Panel information on the device page (firmware, model, serial number, MAC address), read once at start
- *Panel clock* sensor (read every hour, with the difference from Home Assistant) and a *Set panel clock* button
- Switches for outputs named in the options (empty by default; only outputs programmed for mySmartControl/GI,
  never a siren output). Experimental
- When adding the integration, panels on the network are found and offered, with address and port filled in
- Diagnostics include the raw clock and output answers; serial number and MAC address are left out
- Faults blueprint: a fault is also reported when its sensor goes from *unknown* to on, and not again after a
  restart or reload
- New blueprint *AlphaVision – arm and disarm on a schedule*: arm at a set time on chosen days, optionally disarm
  (only when armed, never during an alarm), a warning beforehand, a message when the panel did not arm, and
  optionally no arming when someone is home. The panel's own time switch cannot be reached over the interface
- *Set panel clock* is off by default and only writes when the panel's clock reads within a day of Home
  Assistant's; afterwards it checks the new time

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
