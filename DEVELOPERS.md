# Developers

## Layout

| File | What |
|---|---|
| `client.py` | Connection, framing, encryption, commands, event parsing. No Home Assistant imports. |
| `coordinator.py` | Full poll every 30 s, live listener (pushed packets every second, zones every 2 s), events to the bus, walk test, repair notices. |
| `alarm_control_panel.py` | One entity per section and *Whole system*; optional codes; Home/Night sections. |
| `binary_sensor.py` | Zones, tamper, ready to arm, fire, intrusion. Zone entities belong to their zone device (`entity.py`); zone devices and areas are made in `__init__.py`. |
| `zones.py` | Zone kind from configured fire zone types, else from the zone name. |
| `sensor.py`, `switch.py`, `button.py` | Last event, walk test, device status; walk test and bypass switches; clear alarm memory. |
| `config_flow.py` | Set-up, options, reconfigure, key re-entry. |
| `diagnostics.py` | Diagnostics with codes, key, address and user names removed. |

All panel access goes through `coordinator.operation_lock`, so a command never runs in the middle of a poll.

## Tests

```bash
python -m venv .venv && . .venv/bin/activate
pip install pytest-homeassistant-custom-component pycryptodome
python -m pytest -q tests
```

The tests use a fake panel (`tests/conftest.py`); no network access is needed.

## Testing on a real panel

1. Read only first: add the integration without a user code and check sections, zones and events.
2. Then arm and disarm one section within the exit delay, with the monitoring centre informed.
3. Download the diagnostics and open an issue with what you found, for example the zone type numbers of your fire
   zones or event ids of exit/entry delay. Never post codes or keys.

## Rules

- Never log codes, keys or full payloads of arm, disarm or bypass commands.
- Keep the Apache-2.0 headers and add a modification line to every file you change.
- Describe protocol details in your own words; do not copy vendor documentation or software.
