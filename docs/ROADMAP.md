# Roadmap

## v0.1 — foundations (current)

- [x] `core/loader.py` via pyang
- [x] `core/state_gen.py` — types, ranges, patterns, enums, lists
- [x] `core/netconf_server.py` — hello, get, get-config (subset)
- [x] `core/cli.py` — serve / probe
- [x] example module + end-to-end demo script
- [ ] CI on GitHub Actions

## v0.2 — make it a real device

- [ ] `<edit-config>` with candidate + running datastores (RFC 6241)
- [ ] `<commit>` / `<discard-changes>` / `<copy-config>`
- [ ] NMDA operational datastore distinction (RFC 8342)
- [ ] SSH transport via asyncssh (RFC 6242 §3)
- [ ] chunked framing (RFC 6242 §4.2)

## v0.3 — scenarios component

- [ ] YAML scenario format
- [ ] `link-flap`, `config-drift`, `candidate-race` first
- [ ] ground-truth event log emitter
- [ ] scenario replay (deterministic given seed + YAML)

## v0.4 — verify component

- [ ] trace parser for ncclient session logs
- [ ] coverage report
- [ ] constraint violation report
- [ ] undeclared-deviation detection

## v0.5 — gNMI

- [ ] gNMI `Get` + `Subscribe` stream, fed from the same SchemaNode/state
- [ ] gRPC server
- [ ] OpenConfig paths

## v1.0 — shipping

- [ ] Performance: 100 simulated devices on a laptop
- [ ] Docker image with the five most-requested modules preloaded
- [ ] Documentation: "migrating from netconf-console mocks" guide

## Non-goals

- Full NETCONF implementation competitive with netopeer2
- Production use as a DUT replacement
- Vendor-specific CLI translation
