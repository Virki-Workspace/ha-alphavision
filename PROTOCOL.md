# The generic interface (GI)

How this integration talks to an AlphaVision panel, in our own words. Everything here was learnt by observing our
own panel and by comparing with the open-source UNii projects credited in [CREDITS.md](CREDITS.md). It is not an
official specification; Alphatronics may change the interface in new firmware. Values marked *to confirm* have not
been verified on a real panel yet.

## Transport

| | Basic encryption (used here) | Full encryption (not used) |
|---|---|---|
| Transport | TCP | UDP |
| Port | 6502 (default) | 6502 (default) |
| Encryption | AES-128 in counter mode with the shared key | AES-128 with session keys from a random handshake, plus a message authentication code |
| Protocol byte | 5 (4 = no key) | 3 |

The panel accepts one connection at a time. That includes the installer software, which uses its own separate
protocol on another port; this integration neither uses nor documents that protocol.

## Message layout

Every message is a 14-byte header, an encrypted body and a 2-byte checksum.

| Bytes | Field |
|---|---|
| 0–1 | Session id (FFFF until the panel assigns one) |
| 2–5 | Sequence number of this side |
| 6–9 | Last sequence number received from the other side |
| 10 | Protocol (5 = basic encryption) |
| 11 | Packet type (1 = connection set-up, 2 = normal) |
| 12–13 | Total length including the checksum |

Body: command (2 bytes), data length (2 bytes), data, zero padding to a multiple of 16 bytes for the whole message.
The body is encrypted with AES-128-CTR; the key is the shared key padded with spaces to 16 characters, the counter
starts at the first 12 header bytes followed by four zero bytes. The checksum is CRC-16 (polynomial 0x1021, start
value 0) over header and encrypted body. All numbers are big-endian.

## Connection

1. Client sends **0x0001** (connection request). The panel answers **0x0002** (accepted) or **0x0003** (denied, for
   example because another connection is open).
2. **0x0012 / 0x0013** keep the connection alive when nothing else is sent for a while.
3. **0x0014** closes the connection, so the panel frees the slot at once.

## Commands used by this integration

| Command | Answer | What |
|---|---|---|
| 0x0106 | 0x0105 | Zone status (all zones). The panel also sends 0x0105 on its own when a zone changes. |
| 0x0116 | 0x0117 | Section status. Request data: one byte per section number wanted. Answer: pairs (section, state). |
| 0x0112 | 0x0113 | Arm sections. Data: 00, user code (8 bytes), then per section: section number, 01. Answer: pairs (section, result). |
| 0x0114 | 0x0115 | Disarm sections, same layout. |
| 0x0118 / 0x011A | 0x0119 / 0x011B | Bypass / unbypass a zone. Data: 00, user code, zone number (2 bytes). |
| 0x0140 | 0x0141 | Zone arrangement: names and types, in blocks of records of 22 bytes. |
| 0x0102 | 0x0103 | Event, pushed by the panel. The client acknowledges each with 0x0103 and the event id. |
| 0x0108 | 0x0107 | Device status (modules). Layout *to confirm*; shown raw. |
| 0x0109 | | Clear alarm memory. Data and answer *to confirm*. |
| 0x0130 | 0x0131 | Section names. Request data `00 01`. Answer (seen on firmware 5.08): one record of 18 bytes per section, section 1 first: 2 bytes (01 for sections 1–2 and 00 for 3–8 on our panel; meaning *to confirm*, perhaps "in use"), then the name in 16 bytes padded with spaces. Default names ("SECTIE n") are not used. |

Other commands exist (ready-to-arm, group names, flush event buffer, general response) but are not used.

**User code:** the digits packed two per byte ("1234" → 12 34), at most 8 digits, the rest of the 8-byte field zero.

**Section states:** 0 not programmed, 1 armed, 2 disarmed, 3 disarmed and ready to arm, 4 disarmed and not ready,
5 not authorised, 6 system error.

**Arm results:** 1 armed, 2 not ready, 3 not authorised. **Disarm results:** 1 disarmed, 2 system error,
3 not authorised.

**Zone status:** zone *n* is the byte at offset 3 + 2 × (*n* − 1). Low nibble: 0 rest, 1 alarm (open / detecting),
2 tamper, 4 masking, F zone not used. Bits 0x10 (bypassed) and 0x40 (low battery) *to confirm*.

**Events:** id (bytes 2–3), date and time (4–9: year − 2000, month, day, hour, minute, second), text (10–25),
user number and name (26–43), zone number and name (44–61), device number and name (62–78), bus (79), and a
32-bit section mask (80–83, bit 0 of byte 83 = section 1). Known ids: 1 intrusion, 25 section armed, 28 section
disarmed. Ids for exit and entry delay, fire and other alarms *to confirm*; every event is passed on to Home
Assistant with its text.

What the interface cannot do: read the panel's history, mirror the keypad display, sound outputs or change
programming.

## ML, XL and UNii

| | AlphaVision ML | AlphaVision XL | UNii |
|---|---|---|---|
| Generic interface | Yes, basic (TCP) and full (UDP) | Same interface | Same family of interface |
| Tested with this integration | Runs, firmware 5.08 (arming not yet tested) | Not yet | Not by us; see the upstream projects |
| Zones / sections | Up to 100 / 8 | More; read from the panel | Model dependent |
| Section status request | List of section numbers | Same (expected) | Earlier projects sent a bit mask, which on the ML only returned section 1 |
| Zone status request | One data byte (without: *to confirm*) | Expected the same | One data byte |
| Events | Acknowledgement expected | Expected the same | Not acknowledged in earlier projects |

Corrections and test reports for the XL or other firmware are welcome: open an issue with the diagnostics file.
