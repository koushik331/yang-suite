# yang-suite

**An end-to-end YANG simulation harness.** Turn any YANG module into a
synthetic NETCONF/gNMI-speaking "device," inject realistic failure
scenarios, and verify real devices against their advertised models.

Three tightly-integrated components:

| Component | What it does | Status |
|-----------|--------------|--------|
| [`core/`](core/) — **yangsim-core** | Loads any YANG module, auto-generates a conformant state tree, serves it over NETCONF (and gNMI, WIP). | working skeleton |
| [`scenarios/`](scenarios/) — **yangsim-scenarios** | Scriptable failure/drift injection: link flaps, config drift, candidate-datastore conflicts, partial commits. | design |
| [`verify/`](verify/) — **yangsim-verify** | Given a NETCONF/gNMI trace + YANG module, reports coverage, constraint violations, and undeclared deviations. | design |

## Why this exists

Every vendor ships a NETCONF/YANG stack. Almost none of them ship a good
simulator. Test harnesses built around `pyang --tree` or hand-written
mocks drift from the real models. Automation teams write against those
mocks, then discover on real hardware that the model is stricter (or
looser) than they thought.

`yang-suite` flips it: the YANG module *is* the contract, and the
simulator, the scenario runner, and the conformance checker all consume
that same contract. If your automation works against `yangsim-core`, it
works against anything that claims to implement the same module.

## Who this is for

- **Network automation teams** who want laptop-scale test fixtures
  without standing up vendor VMs.
- **YANG module authors** (IETF, OpenConfig, vendor-proprietary) who
  want to validate their model against a runnable reference before
  shipping it.
- **Platform teams** evaluating NSO / Paragon / Crosswork / Anuta and
  need a model-accurate baseline to compare against.

## Quickstart

```bash
git clone https://github.com/koushik331/yang-suite.git
cd yang-suite/core
pip install -e .

# Serve ietf-interfaces on localhost:8300 with synthetic state
yangsim-core serve --module ietf-interfaces --port 8300

# From another terminal
yangsim-core probe --host localhost --port 8300 --xpath /interfaces/interface
```

See [`core/README.md`](core/README.md) for the full flow.

## Design principles

1. **The YANG module is the source of truth.** We don't hand-write
   mock responses. State is generated from the schema with type-aware
   random data honoring `range`, `length`, `pattern`, `must`, `when`.
2. **Standards, not vibes.** NETCONF per RFC 6241, datastores per
   RFC 8342 (NMDA), gNMI per the OpenConfig spec. Deviations are
   declared explicitly, not papered over.
3. **Reproducibility first.** Every run is seeded; every scenario
   emits a ground-truth event log; every verification pass is a
   deterministic function of `(trace, module) → report`.
4. **Demo-able on a laptop.** If it needs Kubernetes to run, it's in
   the wrong layer.

## Status

This repo is in active scaffolding (April 2026). `core/` has a working
loader + synthetic-state generator + minimal NETCONF `<get>` responder.
`scenarios/` and `verify/` are designed but not implemented.

See [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Who built this

[Kiran Koushik Agrahara Sreenivasa](https://www.linkedin.com/in/kiran-koushik-agrahara-sreenivasa/) — IETF author/editor of
[RFC 9742 (Syslog YANG)](https://datatracker.ietf.org/doc/rfc9742/),
[RFC 7420 (PCEP MIB)](https://datatracker.ietf.org/doc/html/rfc7420),
[RFC 7257 (VPLS MIB)](https://datatracker.ietf.org/doc/html/rfc7257),
and [RFC 6445 (MPLS-TE FRR MIB)](https://datatracker.ietf.org/doc/html/rfc6445).

## License

MIT. See [LICENSE](LICENSE).
