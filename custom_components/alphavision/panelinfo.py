#
# Copyright 2026 Virki
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
"""Parsing of equipment information, panel clock, outputs and discovery replies.

Only the equipment information layout is documented (py-unii, UNii). The clock
and output answers of the ML are read defensively and kept raw as well, so the
layout can be confirmed on a real panel.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any


def _text(raw: bytes) -> str:
    return raw.decode("latin-1", errors="replace").strip(" \x00\r\n\t")


def parse_equipment(raw: bytes | None) -> dict[str, Any]:
    """Equipment information answer (0x0143): message version 1 (AlphaVision ML), or 2 or 3 as on the UNii."""
    if not raw or len(raw) < 21:
        return {}
    info: dict[str, Any] = {}
    try:
        version = raw[1]
        if version == 1:
            # AlphaVision ML (firmware 5.08): software version, build date and the name as
            # text ending in a zero byte each, without length bytes.
            parts = raw[2:].split(b"\x00")
            if len(parts) < 3:
                return {}
            info["software_version"] = _text(parts[0])
            info["software_date"] = _text(parts[1])
            if _text(parts[2]):
                info["name"] = _text(parts[2])
            return info
        if version == 2:
            info["software_version"] = _text(raw[2:7]).rstrip(".")
            info["software_date"] = _text(raw[7:19])
        elif version == 3:
            info["software_version"] = _text(raw[2:19])
        else:
            return {}
        length = raw[19]
        info["name"] = _text(raw[20 : 20 + length])
        rest = raw[20 + length :]
        if len(rest) >= 6:
            info["max_zones"] = int.from_bytes(rest[0:2], "big")
            info["max_sections"] = rest[3]
            info["max_users"] = int.from_bytes(rest[4:6], "big")
        if version == 3 and len(rest) > 7:
            device_id = _text(rest[7 : 7 + rest[6]])
            info["device_id"] = device_id
            if len(device_id) >= 21:
                info["serial_number"] = device_id[:9]
                mac = device_id[-12:].lower()
                info["mac"] = ":".join(mac[i : i + 2] for i in range(0, 12, 2))
    except (IndexError, ValueError):
        return {}
    return info


def _plausible(values: list[int]) -> bool:
    year, month, day, hour, minute, second = values
    return 0 <= year <= 99 and 1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60 and second < 60


def _from_bcd(byte: int) -> int | None:
    high, low = byte >> 4, byte & 0x0F
    return None if high > 9 or low > 9 else high * 10 + low


def find_time(raw: bytes | None) -> tuple[int, str, datetime] | None:
    """Find year, month, day, hour, minute, second in the clock answer (0x0145).

    Tries plain bytes (as in panel events) and packed decimals, from the start.
    Returns (offset, "bin" or "bcd", the time) or None.
    """
    if not raw:
        return None
    for offset in range(0, max(0, len(raw) - 5)):
        chunk = list(raw[offset : offset + 6])
        for encoding in ("bin", "bcd"):
            values = chunk if encoding == "bin" else [_from_bcd(b) for b in chunk]
            if None in values or not _plausible(values):
                continue
            year, month, day, hour, minute, second = values
            try:
                return offset, encoding, datetime(2000 + year, month, day, hour, minute, second)
            except ValueError:
                continue
    return None


def build_time(raw: bytes, moment: datetime) -> bytes | None:
    """The clock answer with a new time, in the same layout: the payload to write (0x0146)."""
    found = find_time(raw)
    if found is None:
        return None
    offset, encoding, _ = found
    values = [moment.year - 2000, moment.month, moment.day, moment.hour, moment.minute, moment.second]
    if encoding == "bcd":
        values = [(v // 10) << 4 | (v % 10) for v in values]
    data = bytearray(raw)
    data[offset : offset + 6] = bytes(values)
    return bytes(data)


def parse_outputs(raw: bytes | None, count: int = 8) -> dict[int, bool]:
    """Best reading of the output status answer (0x011F); confirmed layouts only.

    Accepted: one byte per output (0 or 1), optionally after a version byte.
    Anything else gives no states, so switches then show an assumed state.
    """
    if not raw:
        return {}
    for body in (raw, raw[1:]):
        if len(body) >= count and all(b in (0, 1) for b in body[:count]):
            return {i + 1: bool(body[i]) for i in range(count)}
    return {}


def parse_discovery(reply: bytes) -> dict[str, Any] | None:
    """Reply to "Alphatronics EQUIPMENT ID?" (UDP 43726), for example
    D=2;N=AlphaVision ML;V=5.08;H=http://10.0.0.5:0/;M=94:31:9B:00:00:01;I=HOUSE;R=6900;G=6502;
    """
    text = reply.decode("latin-1", errors="replace")
    fields = {}
    for part in text.split(";"):
        key, sep, value = part.partition("=")
        if sep:
            fields[key.strip()] = value.strip()
    if "M" not in fields or "N" not in fields:
        return None
    try:
        gi_port = int(fields.get("G", "0"))
    except ValueError:
        gi_port = 0
    return {
        "model": fields["N"],
        "version": fields.get("V"),
        "mac": fields["M"].lower(),
        "house_id": fields.get("I"),
        "port": gi_port,
    }
