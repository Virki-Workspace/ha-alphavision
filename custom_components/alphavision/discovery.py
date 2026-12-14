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
"""Find panels on the local network, as the installer software does.

A UDP broadcast "Alphatronics EQUIPMENT ID?" to port 43726; each panel answers
the sender with its model, firmware, MAC address and generic interface port.
Read only: it changes nothing on the panel.
"""
from __future__ import annotations

import asyncio
import logging
import socket
from typing import Any

from .panelinfo import parse_discovery

_LOGGER = logging.getLogger(__name__)

DISCOVERY_PORT = 43726
DISCOVERY_QUESTION = b"Alphatronics EQUIPMENT ID?"


class _Listener(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.found: dict[str, dict[str, Any]] = {}

    def datagram_received(self, data: bytes, addr: tuple) -> None:
        info = parse_discovery(data)
        if info:
            info["host"] = addr[0]
            self.found[info["mac"]] = info


async def async_discover(timeout: float = 2.0) -> list[dict[str, Any]]:
    """Panels that answered within the timeout: host, port, mac, model, version, house_id."""
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.setblocking(False)
    try:
        sock.bind(("", 0))
        transport, protocol = await loop.create_datagram_endpoint(_Listener, sock=sock)
    except OSError as err:
        sock.close()
        _LOGGER.debug("Discovery not possible: %s", err)
        return []
    try:
        transport.sendto(DISCOVERY_QUESTION, ("255.255.255.255", DISCOVERY_PORT))
        await asyncio.sleep(timeout)
    except OSError as err:
        _LOGGER.debug("Discovery broadcast failed: %s", err)
    finally:
        transport.close()
    return list(protocol.found.values())
