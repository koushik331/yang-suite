"""Minimal NETCONF-over-TCP server.

This is intentionally *not* a full NETCONF implementation. It's the
smallest thing that speaks the wire format well enough that netconf
clients (ncclient, netopeer2-cli) can poke at it and get sensible
responses. Framing per RFC 6242 §4.1 (end-of-message marker `]]>]]>`
for :base:1.0; chunked framing is on the roadmap).

What we support:
  - <hello> exchange with capability advertisement
  - <get> returning the full synthetic state
  - <get-config> returning the config-true subset
  - XPath filter (select= attribute)

What we don't:
  - <edit-config> (next)
  - Subtree filters (only XPath)
  - SSH transport (RFC 6242 §3) — add nchssh or paramiko server later
  - Confirmed commit, candidate datastore, NMDA
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from lxml import etree

from .loader import SchemaNode

EOM = b"]]>]]>"
NS_NETCONF = "urn:ietf:params:xml:ns:netconf:base:1.0"

HELLO = f"""<?xml version="1.0" encoding="UTF-8"?>
<hello xmlns="{NS_NETCONF}">
  <capabilities>
    <capability>urn:ietf:params:netconf:base:1.0</capability>
    <capability>urn:ietf:params:netconf:capability:xpath:1.0</capability>
  </capabilities>
  <session-id>1</session-id>
</hello>""".encode()


class NetconfServer:
    def __init__(self, schema: SchemaNode, state: dict[str, Any], module_namespace: str = "urn:yangsim"):
        self.schema = schema
        self.state = state
        self.ns = module_namespace

    async def serve(self, host: str, port: int) -> None:
        server = await asyncio.start_server(self._handle, host, port)
        addrs = ", ".join(str(sock.getsockname()) for sock in server.sockets)
        print(f"yangsim-core serving on {addrs}", flush=True)
        async with server:
            await server.serve_forever()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        try:
            writer.write(HELLO + EOM)
            await writer.drain()

            framer = _Framer(reader)

            # consume client hello
            await framer.next_message()

            while True:
                msg = await framer.next_message()
                if msg is None:
                    break
                try:
                    reply = self._dispatch(msg)
                except Exception as e:  # never leak exceptions to the transport
                    reply = _rpc_error(None, "operation-failed", f"{type(e).__name__}: {e}")
                writer.write(reply + EOM)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionResetError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            _ = peer  # debug hook


    def _dispatch(self, raw: bytes) -> bytes:
        try:
            root = etree.fromstring(raw)
        except etree.XMLSyntaxError as e:
            return _rpc_error(None, "malformed-message", str(e))

        msg_id = root.get("message-id")
        op = None
        for child in root:
            if isinstance(child.tag, str):
                op = etree.QName(child).localname
                break

        if op == "close-session":
            return _rpc_ok(msg_id)
        if op == "get":
            return self._handle_get(msg_id, root, config_only=False)
        if op == "get-config":
            return self._handle_get(msg_id, root, config_only=True)

        return _rpc_error(msg_id, "operation-not-supported", f"op={op}")

    def _handle_get(self, msg_id: Optional[str], rpc: etree._Element, config_only: bool) -> bytes:
        filter_elem = rpc.find(f".//{{{NS_NETCONF}}}filter")
        xpath = None
        if filter_elem is not None and filter_elem.get("type") == "xpath":
            xpath = filter_elem.get("select")

        data_xml = _serialize(self.schema, self.state, self.ns, config_only=config_only, xpath=xpath)

        attrs = f'message-id="{msg_id}"' if msg_id else ""
        return (
            f'<rpc-reply xmlns="{NS_NETCONF}" {attrs}>'
            f'<data>{data_xml}</data>'
            f'</rpc-reply>'
        ).encode()


class _Framer:
    """Wraps an asyncio StreamReader and yields RFC 6242 end-of-message
    framed chunks. Retains leftover bytes across calls — critical when
    multiple messages arrive in a single TCP read."""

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


def _rpc_ok(msg_id: Optional[str]) -> bytes:
    attrs = f'message-id="{msg_id}"' if msg_id else ""
    return f'<rpc-reply xmlns="{NS_NETCONF}" {attrs}><ok/></rpc-reply>'.encode()


def _rpc_error(msg_id: Optional[str], tag: str, detail: str) -> bytes:
    attrs = f'message-id="{msg_id}"' if msg_id else ""
    return (
        f'<rpc-reply xmlns="{NS_NETCONF}" {attrs}>'
        f'<rpc-error>'
        f'<error-type>protocol</error-type>'
        f'<error-tag>{tag}</error-tag>'
        f'<error-severity>error</error-severity>'
        f'<error-message>{_xml_escape(detail)}</error-message>'
        f'</rpc-error></rpc-reply>'
    ).encode()


def _xml_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _yang_str(v) -> str:
    """YANG serializes booleans as 'true'/'false' (RFC 7950 §9.5) — Python's
    default `str(True)` gives 'True', which parsers reject."""
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _serialize(
    schema: SchemaNode,
    state: Any,
    ns: str,
    config_only: bool,
    xpath: Optional[str] = None,
) -> str:
    # XPath filter is honored at the *top-level* container name only, for now.
    # Full XPath evaluation is out of scope for v0.1 — this matches what most
    # real devices implement partially anyway.
    root_name = schema.name
    parts: list[str] = []
    parts.append(f'<{root_name} xmlns="{ns}">')

    if xpath:
        target = xpath.strip("/").split("/")[0] if "/" in xpath else xpath.strip("/")
        for child in schema.children:
            if child.name != target:
                continue
            if config_only and not child.config:
                continue
            parts.append(_serialize_node(child, state.get(child.name), config_only))
    else:
        for child in schema.children:
            if config_only and not child.config:
                continue
            if child.name in state:
                parts.append(_serialize_node(child, state[child.name], config_only))

    parts.append(f'</{root_name}>')
    return "".join(parts)


def _serialize_node(schema: SchemaNode, value: Any, config_only: bool) -> str:
    if value is None:
        return ""
    if schema.kind in {"container", "case"}:
        inner = "".join(
            _serialize_node(c, value.get(c.name), config_only)
            for c in schema.children
            if (not config_only or c.config) and c.name in value
        )
        return f'<{schema.name}>{inner}</{schema.name}>'
    if schema.kind == "list":
        return "".join(
            f'<{schema.name}>' +
            "".join(
                _serialize_node(c, entry.get(c.name), config_only)
                for c in schema.children
                if (not config_only or c.config) and c.name in entry
            ) +
            f'</{schema.name}>'
            for entry in value
        )
    if schema.kind == "leaf-list":
        return "".join(f'<{schema.name}>{_xml_escape(_yang_str(v))}</{schema.name}>' for v in value)
    if schema.kind == "leaf":
        if value == [None]:
            return f'<{schema.name}/>'
        return f'<{schema.name}>{_xml_escape(_yang_str(value))}</{schema.name}>'
    return ""
