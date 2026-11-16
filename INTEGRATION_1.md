# Read-only observation integration milestone

The versioned `observations` CLI exports exact retained observations, health and provenance from a separately anchored, verified immutable prefix. The accepted recorder, normalizer, stores, configurations and archive history are preserved. No new public acquisition was performed.

- Contract: `docs/integration-1/INTERFACE.md`
- Operator run steps: `docs/integration-1/SETUP.md`
- Machine schema: `schemas/observations-v1.schema.json`
- Results: `docs/integration-1/REPORT.md`
- Origin handoff: `docs/integration-1/ORIGIN_HANDOFF.md`
- New validation evidence: `evidence/integration-1/`

74 regressions pass, including 14 new consumer-interface regressions. The derived actual evidence contains all 21 previously accepted launch prices, correctly stale at the retained evaluation time, with 12 absent Hyperliquid provider timestamps. A separate synthetic prefix demonstrates cooldown and clock states. Larger history, consumer wiring, continuous coverage, separate hosting, equivalent independent corroboration and account/admission authority remain outside this milestone.
