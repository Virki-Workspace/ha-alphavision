#
# Copyright 2024 unii-security (Original)
# Copyright 2026 andy911850 (Modifications)
# Copyright 2026 Virki (Modifications: section request, event handling, zone bits)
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
"""Client for the Alphatronics generic interface (TCP, basic encryption)."""
import asyncio
import socket
import struct
import logging
from typing import Optional, Dict, Any, Tuple
from Crypto.Cipher import AES
from Crypto.Util import Counter

from .const import EVENT_SECTION_ARMED, EVENT_SECTION_DISARMED

_LOGGER = logging.getLogger(__name__)

ZONE_RECORD = 22
ZONES_PER_BLOCK = 44


def parse_zone_block(block: int, data: bytes) -> tuple[dict[int, dict], int]:
    """Zones from one zone arrangement answer (0x0141).

    Records of 22 bytes from byte 3: type, reaction and the name in 16 bytes from the
    second byte of a record. The section of a zone is the byte after its record (seen on
    an AlphaVision ML, firmware 5.08: 2 for the zones in section 2, 1 for the others).
    Returns the zones with a name, and the number of records read.
    """
    inputs: dict[int, dict] = {}
    offset = 3
    count = 0
    while offset + ZONE_RECORD <= len(data):
        input_num = (block - 1) * ZONES_PER_BLOCK + count + 1
        name = data[offset + 3 : offset + 19].decode("utf-8", errors="replace").strip()
        if name and not all(c == "\x00" for c in name) and "VRIJE TEKST" not in name:
            after = offset + ZONE_RECORD
            section = data[after] if after < len(data) else None
            inputs[input_num] = {
                "name": name,
                "sensor_type": data[offset + 1],
                "reaction": data[offset + 2],
                "section": section if section is not None and 1 <= section <= 8 else None,
                # bytes not understood yet, for diagnostics
                "record_rest": (data[offset : offset + 1] + data[offset + 19 : offset + 22]).hex(),
            }
        offset += ZONE_RECORD
        count += 1
    return inputs, count


class AlphaVisionClient:
    def __init__(self, ip: str, port: int = 6502, shared_key: Optional[str] = None):
        self.ip = ip
        self.port = port
        self.shared_key = shared_key
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self.session_id = 0xFFFF
        self.tx_seq = 0
        self.rx_seq = 0
        self._connected = False
        self._lock = asyncio.Lock()
        self._transaction_lock = asyncio.Lock()
        # Section state changes derived from panel events (0x0102):
        # {section_number: state} with 1 = armed, 2 = disarmed.
        self.section_state_events: Dict[int, int] = {}
        # Parsed panel events (0x0102) waiting to be handled by the coordinator.
        self.events: list = []
        # Latest unsolicited zone status (0x0105) pushed by the panel.
        self.last_zone_status: Optional[bytes] = None
        # Latest device status (0x0107) pushed or requested; layout still to map.
        self.last_device_status: Optional[bytes] = None
        # Why the last connect failed: "unreachable", "busy" or "handshake".
        self.last_error: Optional[str] = None

    async def connect(self) -> bool:
        """Establish connection to the panel and perform handshake."""
        async with self._lock:
            if self._connected and self.writer:
                try:
                    if self.writer.is_closing():
                        raise ConnectionResetError
                    return True
                except Exception:
                    self._connected = False

            # Try connecting, with one retry if panel denies (stale slot)
            for attempt in range(2):
                _LOGGER.info(f"Connecting to {self.ip}:{self.port}... (attempt {attempt + 1})")
                try:
                    self.reader, self.writer = await asyncio.wait_for(
                        asyncio.open_connection(self.ip, self.port), timeout=5
                    )

                    # Enable TCP keepalive to detect dead connections
                    sock = self.writer.get_extra_info('socket')
                    if sock:
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                        try:
                            # Linux (where HA runs)
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
                        except (AttributeError, OSError):
                            try:
                                # Windows fallback
                                sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 60000, 10000))
                            except (AttributeError, OSError):
                                pass  # Basic keepalive already enabled
                        _LOGGER.debug("TCP keepalive enabled (60s idle, 10s interval)")

                    # Handshake: Send 0x0001, accept any response
                    if await self._send_command(0x0001):
                        resp = await self._recv_response()  # Accept any cmd
                        if resp:
                            cmd = resp.get('command', 0)
                            if cmd == 0x0002:
                                _LOGGER.debug("Connected")
                                self._connected = True
                                self.last_error = None
                                return True
                            elif cmd == 0x0003:
                                self.last_error = "busy"
                                _LOGGER.debug("Connection denied by the panel (in use). Retrying in 3 s")
                                await self._close_socket()
                                await asyncio.sleep(3)
                                continue
                            else:
                                self.last_error = "handshake"
                                _LOGGER.debug("Unexpected handshake response: 0x%04x", cmd)
                        else:
                            # Socket open but no valid answer: usually a wrong key.
                            self.last_error = "handshake"

                    await self._close_socket()
                except (OSError, asyncio.TimeoutError) as e:
                    self.last_error = "unreachable"
                    _LOGGER.debug("Connection failed: %s", e)
                    await self._close_socket()
                except Exception as e:  # noqa: BLE001
                    self.last_error = "handshake"
                    _LOGGER.debug("Connection failed: %s", e)
                    await self._close_socket()

            return False

    async def disconnect(self):
        """Cleanly disconnect with NORMAL_DISCONNECT."""
        async with self._lock:
            # Send graceful disconnect so panel frees the connection slot
            if self._connected and self.writer:
                try:
                    await self._send_command(0x0014)  # NORMAL_DISCONNECT
                    await asyncio.sleep(0.2)  # Brief pause for panel to process
                except Exception:
                    pass
            await self._close_socket()
            _LOGGER.info("Disconnected.")

    async def _close_socket(self):
        """Internal socket cleanup."""
        if self.writer:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass
        self.writer = None
        self.reader = None
        self._connected = False
        self.session_id = 0xFFFF
        self.tx_seq = 0
        self.rx_seq = 0

    def _encrypt(self, payload: bytearray, header: bytearray) -> bytearray:
        """Encrypt payload using AES-CTR if shared_key is set."""
        if not self.shared_key:
            return payload

        key_padded = self.shared_key[:16].ljust(16, " ")
        key_bytes = key_padded.encode("utf-8")

        # IV = First 12 bytes of Header + 00000000
        iv = header[:12] + b'\x00\x00\x00\x00'

        ctr = Counter.new(128, initial_value=int.from_bytes(iv, 'big'))
        cipher = AES.new(key_bytes, AES.MODE_CTR, counter=ctr)
        return bytearray(cipher.encrypt(payload))

    def _decrypt(self, payload_enc: bytes, header: bytearray) -> bytearray:
        return self._encrypt(bytearray(payload_enc), header)

    def _calculate_crc16(self, data: bytearray) -> int:
        crc = 0x0000
        poly = 0x1021
        for byte in data:
            crc ^= byte << 8
            for _ in range(8):
                if (crc & 0x8000) > 0:
                    crc = (crc << 1) ^ poly
                else:
                    crc <<= 1
            crc &= 0xFFFF
        return crc

    async def _send_command(self, command_id: int, data: bytes = b"") -> bool:
        """Construct and send a packet."""
        if not self.writer:
            return False

        proto_id = 0x05 if self.shared_key else 0x04
        packet_type = 0x01 if command_id < 0x0008 else 0x02

        # Header (14 bytes)
        header = struct.pack(">HIIBB", self.session_id, self.tx_seq, self.rx_seq, proto_id, packet_type) + b'\x00\x00'
        header = bytearray(header)

        # Payload
        payload = bytearray(struct.pack(">HH", command_id, len(data)) + data)

        # Padding
        packet_len_temp = len(header) + len(payload) + 2
        pad_len = (16 - (packet_len_temp % 16)) % 16
        payload += b'\x00' * pad_len

        # Encrypt
        payload_enc = self._encrypt(payload, header)
        msg = header + payload_enc

        # Update Length in Header (Indices 12, 13)
        total_len = len(msg) + 2
        msg[12] = (total_len >> 8) & 0xFF
        msg[13] = total_len & 0xFF

        # Checksum
        crc = self._calculate_crc16(msg)
        msg += struct.pack(">H", crc)

        try:
            self.writer.write(msg)
            await self.writer.drain()
            self.tx_seq += 1
            return True
        except Exception as e:
            _LOGGER.error(f"Send Failed: {e}")
            await self._close_socket()
            return False

    def _read_packet_body(self, header: bytearray, body: bytes) -> Tuple[int, bytes]:
        """Decrypt a packet body and update the session counters."""
        payload_dec = self._decrypt(body[:-2], header)
        cmd_id = struct.unpack(">H", payload_dec[:2])[0]
        data_len = struct.unpack(">H", payload_dec[2:4])[0]
        data = bytes(payload_dec[4:4 + data_len])
        self.session_id = struct.unpack(">H", header[:2])[0]
        self.rx_seq = struct.unpack(">I", header[2:6])[0]
        return cmd_id, data

    async def _handle_unsolicited(self, cmd_id: int, data: bytes) -> bool:
        """Handle packets the panel sends on its own. Returns True if handled."""
        if cmd_id == 0x0102:
            event = self._parse_event(data)
            if event is not None:
                self.events.append(event)
                # Acknowledge every event so the panel does not resend it.
                await self._send_command(0x0103, struct.pack(">H", event["id"]))
            return True
        if cmd_id == 0x0105:
            self.last_zone_status = data
            return True
        if cmd_id == 0x0107:  # DeviceStatusChanged
            self.last_device_status = data
            return True
        if cmd_id == 0x0013:  # PollAliveResponse
            return True
        return False

    async def _recv_response(self, expected_cmd: Optional[int] = None, timeout: int = 5) -> Optional[Dict[str, Any]]:
        """Receive a response, handling events that arrive in between."""
        if not self.reader:
            return None

        loop = asyncio.get_running_loop()
        start_time = loop.time()
        expected_str = f"0x{expected_cmd:04x}" if expected_cmd is not None else "any"

        for _ in range(20):
            remaining_time = timeout - (loop.time() - start_time)
            if remaining_time <= 0:
                _LOGGER.debug("Timeout waiting for %s", expected_str)
                return None
            try:
                header = bytearray(await asyncio.wait_for(self.reader.readexactly(14), timeout=remaining_time))
                length = struct.unpack(">H", header[12:14])[0]
                if length < 16 or length > 4096:
                    _LOGGER.error("Invalid packet length: %s", length)
                    return None
                body = await asyncio.wait_for(self.reader.readexactly(length - 14), timeout=remaining_time)
                cmd_id, data = self._read_packet_body(header, body)
                _LOGGER.debug("RECV cmd=0x%04x len=%s (expecting %s)", cmd_id, len(data), expected_str)

                if expected_cmd is None or cmd_id == expected_cmd:
                    return {"command": cmd_id, "data": data}
                if not await self._handle_unsolicited(cmd_id, data):
                    _LOGGER.debug("Skipping unexpected cmd 0x%04x", cmd_id)
            except (asyncio.TimeoutError, ConnectionResetError, asyncio.IncompleteReadError) as e:
                _LOGGER.debug("Receive error: %s", e)
                await self._close_socket()
                return None
            except Exception as e:  # noqa: BLE001
                _LOGGER.exception("Unexpected receive error: %s", e)
                await self._close_socket()
                return None
        return None

    @staticmethod
    def _text(raw: bytes) -> str:
        return raw.split(b"\x00", 1)[0].decode("latin-1", errors="ignore").strip()

    def _parse_event(self, data: bytes) -> Optional[Dict[str, Any]]:
        """Parse an EventOccured (0x0102) record.

        Layout: id at 2, date/time at 4 (6 bytes), description at 10 (16),
        user number/name at 26/28, zone number/name at 44/46, device at 62/63,
        bus at 79 and a 32-bit section bitmask at 80 (bit 0 of byte 83 = section 1).
        Shorter records are parsed as far as they go.
        """
        if len(data) < 10:
            return None
        event: Dict[str, Any] = {"id": struct.unpack(">H", data[2:4])[0]}
        y, mo, d, h, mi, se = data[4:10]
        event["timestamp"] = f"{2000 + y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:{se:02d}"
        if len(data) >= 26:
            event["description"] = self._text(data[10:26])
        if len(data) >= 44:
            event["user_number"] = struct.unpack(">H", data[26:28])[0]
            event["user_name"] = self._text(data[28:44])
        if len(data) >= 62:
            event["zone_number"] = struct.unpack(">H", data[44:46])[0]
            event["zone_name"] = self._text(data[46:62])
        if len(data) >= 84:
            event["device_number"] = data[62]
            event["device_name"] = self._text(data[63:79])
            event["bus"] = data[79]
            mask = struct.unpack(">I", data[80:84])[0]
            event["sections"] = [i + 1 for i in range(32) if mask & (1 << i)]
        else:
            event["sections"] = []

        # Arm/disarm events update the section state.
        if event["id"] in (EVENT_SECTION_ARMED, EVENT_SECTION_DISARMED):
            state = 1 if event["id"] == EVENT_SECTION_ARMED else 2
            for sec in event["sections"]:
                self.section_state_events[sec] = state
        _LOGGER.debug("Event id=%s sections=%s", event["id"], event["sections"])
        return event

    async def get_status(self, sections: range = range(1, 9)) -> Optional[Dict[str, Any]]:
        """Fetch the status of the given sections (one byte per section number)."""
        async with self._transaction_lock:
            if await self._send_command(0x0116, bytes(sections)):
                return await self._recv_response(expected_cmd=0x0117)
            return None

    async def get_input_status(self) -> Optional[Dict[str, Any]]:
        """Fetch the status of all inputs."""
        async with self._transaction_lock:
            if await self._send_command(0x0106, b"\x02"):
                return await self._recv_response(expected_cmd=0x0105)
            return None

    async def poll_alive(self) -> bool:
        """Keep the connection alive (0x0012 / 0x0013)."""
        async with self._transaction_lock:
            if await self._send_command(0x0012):
                return await self._recv_response(expected_cmd=0x0013) is not None
            return False

    async def drain_events(self) -> int:
        """Read packets that arrived between polls (events, zone changes)."""
        if not self.reader or not self._connected:
            return 0
        handled = 0
        async with self._transaction_lock:
            while True:
                try:
                    header = bytearray(await asyncio.wait_for(self.reader.readexactly(14), timeout=0.1))
                    length = struct.unpack(">H", header[12:14])[0]
                    if length < 16 or length > 4096:
                        _LOGGER.error("drain_events: invalid packet length: %s", length)
                        break
                    body = await asyncio.wait_for(self.reader.readexactly(length - 14), timeout=1)
                    cmd_id, data = self._read_packet_body(header, body)
                    if await self._handle_unsolicited(cmd_id, data):
                        handled += 1
                except asyncio.TimeoutError:
                    break
                except Exception as e:  # noqa: BLE001
                    _LOGGER.debug("drain_events error: %s", e)
                    break
        return handled

    async def get_input_arrangement(self) -> Dict[str, Dict]:
        """Fetch input arrangement (all blocks)."""
        inputs = {}
        async with self._transaction_lock:
            for block in range(1, 101): # 1 to 100
                payload = struct.pack(">H", block)
                if not await self._send_command(0x0140, payload):
                    _LOGGER.warning(f"Failed to send arrangement request for block {block}")
                    break

                resp = await self._recv_response(expected_cmd=0x0141, timeout=3)
                if not resp or len(resp['data']) < 3:
                     _LOGGER.debug(f"Block {block} empty/invalid response, stopping.")
                     # If block return empty, usually it means end of inputs?
                     # Wait, we decided to purge early exit logic -> BUT if 'data' is basically empty/short,
                     # it means the panel literally has no data for this block.
                     # However, v1.6.7 said "removed early exit".
                     # If the panel returns a VALID packet with 0 inputs, we continue.
                     # If it returns NOTHING or INVALID, we stop?
                     # Let's keep scanning unless error.
                     if not resp: break

                found, items_in_block = parse_zone_block(block, resp['data'])
                inputs.update(found)
                if items_in_block > 0:
                    _LOGGER.debug(f"Block {block}: {items_in_block} records parsed.")

        _LOGGER.info(f"Input arrangement download complete: {len(inputs)} inputs found.")
        return {"inputs": inputs}

    async def get_section_arrangement(self) -> Optional[bytes]:
        """RequestSectionArrangement (0x0130), read only. Returns the raw answer.

        The answer layout is not documented; parse_section_names() only uses it
        when it clearly holds one name per section.
        """
        async with self._transaction_lock:
            if not await self._send_command(0x0130, struct.pack(">H", 1)):
                return None
            resp = await self._recv_response(expected_cmd=0x0131, timeout=3)
        return resp["data"] if resp else None

    @staticmethod
    def _bcd_encode(code: str) -> bytes:
        """Encode a user code as packed decimal digits in an 8-byte field."""
        digits = "".join(ch for ch in str(code) if ch.isdigit())[:16]
        return bytes.fromhex(digits.ljust(16, "0"))

    async def bypass_input(self, input_id: int, user_code: str) -> Optional[int]:
        return await self._control_input(input_id, user_code, 0x0118, 0x0119)

    async def unbypass_input(self, input_id: int, user_code: str) -> Optional[int]:
        return await self._control_input(input_id, user_code, 0x011A, 0x011B)

    async def _control_input(self, input_id: int, user_code: str, cmd_req: int, cmd_resp: int) -> Optional[int]:
        """Bypass or unbypass a zone. Returns the result byte (1 = OK) or None."""
        async with self._transaction_lock:
            payload = bytes([0x00]) + self._bcd_encode(user_code) + struct.pack(">H", input_id)
            if await self._send_command(cmd_req, payload):
                resp = await self._recv_response(expected_cmd=cmd_resp)
                if resp and resp["data"]:
                    return resp["data"][-1]
            return None

    async def arm_sections(self, sections: list, user_code: str) -> Dict[int, int]:
        """Arm sections. Result per section: 1 = armed, 2 = not ready, 3 = not authorised."""
        return await self._control_sections(sections, user_code, 0x0112, 0x0113)

    async def disarm_sections(self, sections: list, user_code: str) -> Dict[int, int]:
        """Disarm sections. Result per section: 1 = disarmed, 2 = system error, 3 = not authorised."""
        return await self._control_sections(sections, user_code, 0x0114, 0x0115)

    async def arm_section(self, section_id: int, user_code: str) -> bool:
        return (await self.arm_sections([section_id], user_code)).get(section_id) == 1

    async def disarm_section(self, section_id: int, user_code: str) -> bool:
        return (await self.disarm_sections([section_id], user_code)).get(section_id) == 1

    async def _control_sections(self, sections: list, user_code: str, cmd_req: int, cmd_resp: int) -> Dict[int, int]:
        """Send an arm or disarm request for one or more sections in one message.

        Payload: 00 + user code (8 bytes) + per section: section number, 01.
        Answer: pairs (section, result).
        """
        async with self._transaction_lock:
            payload = bytes([0x00]) + self._bcd_encode(user_code)
            for sec in sections:
                payload += bytes([sec, 0x01])
            if not await self._send_command(cmd_req, payload):
                return {}
            resp = await self._recv_response(expected_cmd=cmd_resp)
            if not resp:
                return {}
            data = resp["data"]
            results = {data[i]: data[i + 1] for i in range(0, len(data) - 1, 2)}
            _LOGGER.debug("Section control 0x%04x results: %s", cmd_req, results)
            return results

    async def clear_alarm_memory(self, user_code: str) -> bool:
        """ClearAlarmMemory (0x0109). Payload assumed as for other commands: 00 + user code.

        Experimental: the answer is not documented; any reply counts as confirmation.
        """
        async with self._transaction_lock:
            if not await self._send_command(0x0109, bytes([0x00]) + self._bcd_encode(user_code)):
                return False
            return await self._recv_response(timeout=3) is not None

    async def get_device_status(self) -> Optional[bytes]:
        """RequestDeviceStatus (0x0108), read only. Answer layout still to be mapped."""
        async with self._transaction_lock:
            if not await self._send_command(0x0108):
                return None
            resp = await self._recv_response(expected_cmd=0x0107, timeout=3)
            if resp is None:
                return None
            self.last_device_status = resp["data"]
            return resp["data"]

    # --- equipment information, clock and outputs ----------------------------

    async def _request_raw(self, cmd_req: int, cmd_resp: int, data: bytes = b"") -> Optional[bytes]:
        """Send one request and return the raw answer data, or None."""
        async with self._transaction_lock:
            if not await self._send_command(cmd_req, data):
                return None
            resp = await self._recv_response(expected_cmd=cmd_resp, timeout=3)
        return resp["data"] if resp else None

    async def get_equipment_information(self) -> Optional[bytes]:
        """RequestEquipmentInformation (0x0142), read only."""
        return await self._request_raw(0x0142, 0x0143)

    async def get_date_time(self) -> Optional[bytes]:
        """RequestDateTime (0x0144), read only. Answer layout to confirm on a panel."""
        return await self._request_raw(0x0144, 0x0145)

    async def set_date_time(self, data: bytes) -> Optional[bytes]:
        """WriteDateTime (0x0146) with a payload built from the clock answer."""
        return await self._request_raw(0x0146, 0x0147, data)

    async def get_output_status(self) -> Optional[bytes]:
        """RequestOutputStatus (0x011E), read only. Answer layout to confirm on a panel."""
        return await self._request_raw(0x011E, 0x011F)

    async def set_output(self, output: int, on: bool, user_code: str) -> Optional[int]:
        """SetOutput (0x011C). Experimental: payload as for bypass (00 + code + number + state).

        The panel only switches outputs set to "mySmartControl/GI" in its programming.
        Returns the last byte of the answer (1 = OK) or None.
        """
        payload = bytes([0x00]) + self._bcd_encode(user_code) + bytes([output, 0x01 if on else 0x00])
        data = await self._request_raw(0x011C, 0x011D, payload)
        return data[-1] if data else None
