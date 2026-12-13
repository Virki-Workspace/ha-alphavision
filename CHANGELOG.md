# Changelog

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
