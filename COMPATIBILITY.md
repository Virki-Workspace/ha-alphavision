# Compatibility

| Panel | Firmware | Status | Notes |
|---|---|---|---|
| AlphaVision ML | 5.08 | Runs (3.1.0): status, zones, names, fire, walk test | Generic interface enabled: TCP, basic encryption, port 6502. Arming and disarming tested against a simulated panel only. |
| AlphaVision ML | 5.02–5.06 | Expected to work | Not tested |
| AlphaVision XL | – | Untested | Same generic interface; zone and section counts are read from the panel |
| UNii | – | Not targeted | Use the upstream projects in CREDITS.md |

Home Assistant 2025.1 or newer.

## Still to confirm on a real panel

- Zone type numbers of fire zones (until then: the *Fire zone types* option or the zone name)
- Event ids for exit delay, entry delay and fire alarm
- Layout of the device status (mains, battery, tamper of modules)
- Clear alarm memory: data and answer
- Zone status bits for bypassed and low battery

Tested a panel or firmware not listed here? Open an issue with the diagnostics file (codes, key and address are
removed automatically).
