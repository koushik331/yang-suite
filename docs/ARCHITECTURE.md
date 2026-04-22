# Architecture notes

## Three components, one contract

```
          YANG module(s)
              │
              ▼
     ┌────────────────────┐
     │    loader.py       │  pyang → SchemaNode (our own frozen view)
     └────────┬───────────┘
              │ SchemaNode tree
   ┌──────────┼──────────────────────────┐
   ▼          ▼                          ▼
┌─────────┐ ┌───────────────┐      ┌─────────────────┐
│ state_  │ │ scenarios/    │      │ verify/         │
│ gen.py  │ │ (future)      │      │ (future)        │
│         │ │               │      │                 │
│ random  │ │ scripted fault│      │ trace + schema  │
│ + rules │ │ injection     │      │ → report        │
└────┬────┘ └───────┬───────┘      └─────────────────┘
     │              │
     └──────┬───────┘
            ▼
    ┌────────────────────┐
    │ netconf_server.py  │  asyncio TCP server, RFC 6241 subset
    └────────────────────┘
```

## Why pyang as the loader

1. It's the reference implementation — if it parses there, it's valid.
2. We don't want to re-derive derived types, typedefs, groupings,
   augments, or deviations. pyang already does all of that, and we'd
   reintroduce bugs if we rolled our own.
3. We freeze pyang's output into our own `SchemaNode` dataclass so
   downstream components (`state_gen`, `netconf_server`, `verify`)
   don't carry a runtime dependency on pyang's `Statement` objects.
   That keeps the layering testable.

## Why our own tiny NETCONF server

There are two reasonable choices: embed netopeer2/sysrepo (mature,
heavyweight, C) or write the minimum we need in Python. We chose
Python because:

- The server is not the product — the *schema-driven state generation*
  is. A 250-line asyncio server is ~1% of the code and lets us keep
  everything inspectable from a single interpreter.
- We never plan to run thousands of simulated devices per host. If
  that changes, switch to netopeer2 — the `SchemaNode` + `state_gen`
  layers don't care.

## Why synthetic state beats fixtures

YANG modules have ~dozens of derived types, enumerations, and ranges
each. Writing fixtures by hand means (a) you miss branches, and
(b) when the module changes, your fixtures don't. Synthetic state
regenerates from the schema on every run. The trade-off is values
look random — that's fine for protocol conformance but wrong for
"does this plausibly look like a running backbone." When we need
plausibility, we layer domain-specific generators on top.

## Design decisions to revisit

- **Rejection sampling for `must`/`when`** is adequate for local
  constraints but fails for cross-tree constraints (e.g., `must` that
  references a peer leaf that hasn't been filled in yet). A proper
  constraint solver is a multi-month investment; for now we log and
  move on.
- **No candidate datastore yet** — means no `<edit-config>`. Adding
  candidate + running + NMDA operational is the next major milestone.
- **TCP only, no SSH** — deliberately. Run behind `socat` or
  `netopeer2` if you need SSH in a test environment.
