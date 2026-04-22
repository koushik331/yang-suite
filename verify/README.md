# yangsim-verify (design, not yet implemented)

Given a NETCONF/gNMI trace and the YANG module(s) the device claims
to implement, produce a conformance report:

- **Coverage**: which leaves were exercised, which were never read or
  written. Like line coverage but for YANG.
- **Constraint violations**: responses that contained state that
  violates `range`, `length`, `pattern`, `must`, or `when`.
- **Undeclared deviations**: the device returned state that doesn't
  match the advertised model, but no `deviation` statement declares
  that divergence. These are the silent bugs.
- **Missing-mandatory**: `mandatory true` leaves that were absent in
  `<get-config>` responses where the parent was present.

## Why this is useful

Real-world interop bugs live in the gap between "what the YANG module
says" and "what the device actually does." Today that gap is
discovered by a human reading pyang tree output next to a show-command
dump. `yangsim-verify` automates the diff.

## Input formats

| Source | Format |
|--------|--------|
| ncclient session log | raw XML, `---` message separator |
| pcap of NETCONF-over-TCP | `.pcap` with port filter |
| gNMI subscription capture | protobuf-text or `gnmic --log` output |

## Output

```
$ yangsim-verify check --trace run.log --module ietf-interfaces
module: ietf-interfaces
  coverage:            72% leaves (41/57)
  constraint-violation:
    /interfaces/interface[name='eth7']/mtu = 9600
      violates range "68..9216" declared at ietf-interfaces.yang:142
  undeclared-deviation:
    /interfaces/interface/vendor-counter
      returned by device but not in model (no deviation statement)
  missing-mandatory:
    /interfaces/interface[name='eth3']/type
```

## Relationship to RFC 9196 / pyangbind

RFC 9196 defines a YANG Module Version-Selection mechanism. This tool
is complementary: pyangbind validates that a *single* serialized
document conforms; `yangsim-verify` validates that an *entire
interaction* conforms over time.

## Status

Design only.
