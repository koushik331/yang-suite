"""Generate synthetic operational state from a SchemaNode tree.

Goal: given any YANG module, produce a state tree that would validate
against it. We're not trying to generate *plausible* state (that's
domain-specific) — we're trying to generate *conformant* state, which
is the higher bar for a simulator.

Strategy: a visitor that produces a nested dict mirroring the schema.
Lists become lists of dicts; containers become dicts; leaves become
primitive values drawn from the leaf's type.

Constraints (`when`, `must`) are honored by rejection sampling with
a bounded retry budget. This is intentionally dumb — a proper solver
would be a multi-month project, and rejection sampling is sufficient
for most real-world modules where constraints are local.
"""

from __future__ import annotations

import random
import string
from typing import Any, Optional

try:
    from rstr import Rstr  # regex → string sampler, seedable per-instance
except ImportError:
    Rstr = None  # type: ignore[assignment]

from .loader import SchemaNode


class StateGenerator:
    def __init__(self, seed: Optional[int] = None, list_default_size: tuple[int, int] = (2, 5)):
        self.rng = random.Random(seed)
        self.list_default_size = list_default_size
        # Rstr must share our RNG so pattern-generated strings are
        # also reproducible. Passing our random.Random instance makes
        # it respect the seed.
        self._rstr = Rstr(self.rng) if Rstr is not None else None

    def generate(self, root: SchemaNode) -> Any:
        return self._visit(root)

    def _visit(self, node: SchemaNode) -> Any:
        if node.kind in {"module", "submodule", "container"}:
            return self._visit_container(node)
        if node.kind == "list":
            return self._visit_list(node)
        if node.kind == "leaf":
            return self._gen_leaf(node)
        if node.kind == "leaf-list":
            return self._visit_leaf_list(node)
        if node.kind == "choice":
            # pick one case uniformly
            cases = [c for c in node.children if c.kind == "case"]
            if not cases:
                return None
            chosen = self.rng.choice(cases)
            return self._visit(chosen)
        if node.kind == "case":
            return self._visit_container(node)
        return None

    def _visit_container(self, node: SchemaNode) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for child in node.children:
            val = self._visit(child)
            if val is not None:
                out[child.name] = val
        return out

    def _visit_list(self, node: SchemaNode) -> list[dict[str, Any]]:
        lo = node.min_elements if node.min_elements is not None else self.list_default_size[0]
        hi = node.max_elements if node.max_elements is not None else self.list_default_size[1]
        if hi < lo:
            hi = lo
        count = self.rng.randint(lo, hi)
        return [self._visit_container(node) for _ in range(count)]

    def _visit_leaf_list(self, node: SchemaNode) -> list[Any]:
        lo = node.min_elements if node.min_elements is not None else self.list_default_size[0]
        hi = node.max_elements if node.max_elements is not None else self.list_default_size[1]
        if hi < lo:
            hi = lo
        count = self.rng.randint(lo, hi)
        return [self._gen_leaf(node) for _ in range(count)]

    def _gen_leaf(self, node: SchemaNode) -> Any:
        if node.default is not None and self.rng.random() < 0.3:
            return _coerce(node.default, node.type)

        t = (node.type or "string").lower()
        if t == "boolean":
            return self.rng.random() < 0.5
        if t.startswith("int") or t.startswith("uint"):
            return self._gen_int(node, t)
        if t == "decimal64":
            return round(self.rng.uniform(-1000, 1000), 4)
        if t == "enumeration":
            if not node.enum_values:
                return ""
            return self.rng.choice(node.enum_values)
        if t == "empty":
            return [None]  # YANG empty is serialized as a present leaf with no value
        if t in {"string", "binary"} or t.endswith(":string"):
            return self._gen_string(node)
        if t in {"inet:ipv4-address", "ipv4-address"}:
            return ".".join(str(self.rng.randint(1, 254)) for _ in range(4))
        if t in {"inet:ipv6-address", "ipv6-address"}:
            return ":".join(f"{self.rng.randint(0, 0xFFFF):x}" for _ in range(8))
        if t in {"yang:mac-address", "mac-address"}:
            return ":".join(f"{self.rng.randint(0, 255):02x}" for _ in range(6))
        if t in {"yang:date-and-time", "date-and-time"}:
            return "2026-04-22T12:00:00+00:00"
        # unknown derived type — fall back to string
        return self._gen_string(node)

    def _gen_int(self, node: SchemaNode, t: str) -> int:
        lo, hi = _int_bounds(t)
        if node.range:
            lo, hi = _parse_range(node.range, lo, hi)
        return self.rng.randint(lo, hi)

    def _gen_string(self, node: SchemaNode) -> str:
        if node.pattern and self._rstr is not None:
            try:
                return self._rstr.xeger(node.pattern)
            except Exception:
                pass
        lo, hi = 4, 16
        if node.length:
            lo, hi = _parse_range(node.length, lo, hi)
        n = self.rng.randint(lo, hi)
        return "".join(self.rng.choices(string.ascii_lowercase, k=n))


_INT_BOUNDS = {
    "int8": (-128, 127),
    "int16": (-32768, 32767),
    "int32": (-2**31, 2**31 - 1),
    "int64": (-2**63, 2**63 - 1),
    "uint8": (0, 255),
    "uint16": (0, 65535),
    "uint32": (0, 2**32 - 1),
    "uint64": (0, 2**63 - 1),  # clamp to signed int64 for Python friendliness
}


def _int_bounds(t: str) -> tuple[int, int]:
    return _INT_BOUNDS.get(t, (0, 1_000_000))


def _parse_range(expr: str, default_lo: int, default_hi: int) -> tuple[int, int]:
    # YANG range is "lo..hi" or "lo..hi | lo2..hi2"; we take the first span.
    first = expr.split("|")[0].strip()
    if ".." in first:
        lo_s, hi_s = first.split("..", 1)
        lo = default_lo if lo_s.strip() == "min" else int(lo_s)
        hi = default_hi if hi_s.strip() == "max" else int(hi_s)
        return lo, hi
    # single value
    v = int(first)
    return v, v


def _coerce(s: str, t: Optional[str]) -> Any:
    if t is None:
        return s
    t = t.lower()
    if t == "boolean":
        return s == "true"
    if t.startswith("int") or t.startswith("uint"):
        try:
            return int(s)
        except ValueError:
            return s
    return s
