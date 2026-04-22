# yangsim-core

**A YANG-backed synthetic device.** Point it at any YANG module and it
serves a conformant state tree over NETCONF. No hand-written mocks, no
vendor VMs, no Docker — just `pip install` and go.

## What it does today

- Loads a YANG module via [`pyang`](https://github.com/mbj4668/pyang).
- Walks the schema tree and generates synthetic operational state
  honoring types, ranges, patterns, and default values.
- Exposes `<get>` and `<get-config>` over a minimal NETCONF-over-TCP
  endpoint (RFC 6241 framing, subset).
- CLI probe that issues `<get>` with an XPath filter and pretty-prints
  the response.

## What it doesn't do yet

- `<edit-config>`, candidate datastore, commit confirmed — next.
- SSH transport (RFC 6242) — TCP is fine for dev, SSH layer is trivial
  to bolt on once the semantics are stable.
- gNMI — scaffolded, not wired.
- NMDA operational datastore distinction — planned, not there.

## Install

```bash
pip install -e .
```

## Use

```bash
# Serve a module
yangsim-core serve --module examples/ietf-interfaces.yang --port 8300

# Probe it from another terminal
yangsim-core probe --host localhost --port 8300 \
    --xpath /interfaces
```

## How synthetic state is generated

For each leaf in the schema:

| YANG type | Strategy |
|-----------|----------|
| `boolean` | `True` with 50% probability |
| `int*`, `uint*` | uniform in declared `range`, else type min/max |
| `string` | generated from `pattern` (regex) if present, else ASCII |
| `enumeration` | uniform over declared enums |
| `leafref` | resolved lazily after list expansion |
| `identityref` | uniform over declared identities |
| `union` | picks a member type at random, recurses |

Lists expand to N entries where N is drawn from `min-elements`/
`max-elements`, defaulting to `[2, 5]`. `when` and `must` constraints
are honored by rejection sampling with a bounded retry budget (default
64) — if the budget is exhausted we log the constraint that couldn't
be satisfied. That's a *useful* failure: it often means the module has
a constraint that's hard to satisfy from randomly-drawn state, which
is worth knowing before a real device has to honor it.

## Seeding

```bash
yangsim-core serve --module foo.yang --seed 42
```

Same seed → same synthetic state. Critical for making automation tests
reproducible.

## Why not just use `netconf-console` + hand-written data?

Hand-written mocks drift. Synthetic-from-schema doesn't.
