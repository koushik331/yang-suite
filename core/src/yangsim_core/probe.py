"""Client-side probe: issues <get> against a running yangsim-core server.

Useful as a sanity check and as a copy-pasteable example of what a
minimal NETCONF client looks like over TCP. Production clients should
use ncclient over SSH.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from lxml import etree

EOM = b"]]>]]>"
NS_NETCONF = "urn:ietf:params:xml:ns:netconf:base:1.0"

HELLO = f"""<?xml version="1.0"?>
<hello xmlns="{NS_NETCONF}">
  <capabilities>
    <capability>urn:ietf:params:netconf:base:1.0</capability>
  </capabilities>
</hello>""".encode()


async def probe(host: str, port: int, xpath: Optional[str] = None, config_only: bool = False) -> str:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        framer = _Framer(reader)
        # receive server hello
        await framer.next_message()

        # send client hello
        writer.write(HELLO + EOM)
        await writer.drain()

        op = "get-config" if config_only else "get"
        source = "<source><running/></source>" if config_only else ""
        filt = ""
        if xpath:
            filt = f'<filter type="xpath" select="{xpath}"/>'

        rpc = (
            f'<rpc message-id="101" xmlns="{NS_NETCONF}">'
            f'<{op}>{source}{filt}</{op}>'
            f'</rpc>'
        ).encode()
        writer.write(rpc + EOM)
        await writer.drain()

        reply = await framer.next_message()
        return _pretty(reply) if reply else ""
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


class _Framer:
    def __init__(self, reader: asyncio.StreamReader):
        self.reader = reader
        self.buf = bytearray()

    async def next_message(self) -> Optional[bytes]:
        while True:
            idx = self.buf.find(EOM)
            if idx >= 0:
                msg = bytes(self.buf[:idx])
                del self.buf[: idx + len(EOM)]
                return msg
            chunk = await self.reader.read(4096)
            if not chunk:
                return None if not self.buf else bytes(self.buf)
            self.buf.extend(chunk)


def _pretty(xml_bytes: bytes) -> str:
    try:
        root = etree.fromstring(xml_bytes)
        return etree.tostring(root, pretty_print=True).decode()
    except etree.XMLSyntaxError:
        return xml_bytes.decode(errors="replace")
