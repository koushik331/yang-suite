# yangsim-scenarios (design, not yet implemented)

Scriptable failure/drift injection on top of `yangsim-core`. A
scenario is a declarative YAML description of events to apply against
a running simulator, plus a ground-truth event log the scenario emits
so downstream monitoring/automation can be validated against a known
timeline.

## Planned scenario types

| Scenario | What it does | Why it matters |
|----------|--------------|----------------|
| `link-flap` | Toggles `interfaces/interface/enabled` with configurable cadence + jitter. | Tests BFD, IGP reconvergence, alarm-suppression logic. |
| `config-drift` | Quietly mutates config outside of committed NETCONF changes. | Mimics the "someone logged into CLI and touched it" failure mode. |
| `candidate-race` | Two NETCONF sessions both stage edits to the candidate datastore, both commit. | Exercises RFC 6241 §8.3.4 concurrency. |
| `partial-commit` | Succeeds on half the edits, fails on the other half. | Tests rollback semantics and NSO-style service-impact analysis. |
| `must-violation` | Injects state that *would* violate a `must` constraint if the device enforced it. | Discovers which tools silently tolerate invalid state. |

## Ground-truth event log

Every scenario emits events to `events.ndjson` with monotonic
timestamps and a `scenario_id`. Downstream verification consumes this
log to score detector precision/recall.

## Design

```yaml
# examples/ring-flap.yaml
name: ring-flap
target:
  host: localhost
  port: 8300
seed: 42
timeline:
  - at: 0s
    event: link-flap
    target: /interfaces/interface[name='GigabitEthernet0/1']
    cadence: 2s
    duration: 30s
    jitter: 200ms
  - at: 10s
    event: config-drift
    xpath: /interfaces/interface[name='GigabitEthernet0/2']/mtu
    to: 9000
```

## Status

Design only. Open to feedback — file an issue with a scenario you'd
want first.
