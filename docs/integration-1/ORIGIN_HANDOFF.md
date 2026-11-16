# Origin handoff: observation integration v1

Completed in `/Users/rovik/Documents/setl8-verif` only. Added the compact, versioned, read-only `observations` CLI and schema over existing anchored immutable archives. Existing recorder, normalizer, cooldown, store, archive, health and configuration implementations remain unchanged. The only edited prior file is CLI dispatch; its accepted source is frozen.

The export supplies exact e18 prices, launch/feed/provider/instrument identities, provider versus receipt time, latest successes, availability/freshness/gaps/errors, unfinished requests, provider-wide cooldown decisions and raw/hash/anchor/metadata provenance. Paging binds a consistent archive cutoff, evaluation time and freshness policy. Bounds: 256 captures, 4 MiB JSONL, 16 MiB input, 20 capture events/page, 1 MiB stdout and a 15-second replay subprocess timeout. Failure emits no successful observation document. No retained database is opened by the adapter.

**74 tests pass**, including 14 new interface regressions. The derived actual pages contain all 21 exact previously accepted observations; all 21 are correctly stale at the retained evaluation time and 12 Hyperliquid provider timestamps remain unavailable. No new public acquisition or connectivity claim. Separate synthetic anchored evidence demonstrates deferred, expired and regressed-clock states.

Preservation: 272 protected prior files unchanged, including all retained stores/sidecars/configs/reports/prefixes/anchors/releases. All seven prior prefixes replay with matching source. Current source/contract bundle contains 31 files and reproduces the retained observation page. Graphify updated AST-only. No active verifier recorder process or scratch files remain.

| Item | SHA-256 |
| --- | --- |
| Unchanged actual prefix / separate anchor | `819ddac2aaf38448384886edf0578d09cffe5ac7dad934085b74f8f04ea84b04` |
| New synthetic prefix / separate anchor | `5f0d68b4fba5a272a31f5d33f763d1aeaa3f3c00da7b2e99da841205c5180b66` |
| Frozen observations-v1 source manifest | `a1760876d6a4533639eccac7a098c498663a2caff164b4aaf08e61531df5fc4a` |
| Published observation schema | `de56011ddeefbe3ee440da46c36abe4a8e6c1797545b5a09cda2fb5b8daf376d` |

Review files: `docs/integration-1/REPORT.md`, `INTERFACE.md`, `SETUP.md`; `schemas/observations-v1.schema.json`; `evidence/integration-1/final-audit.json`, `observation-validation.json`, `preservation-check.json`, `fixture-validation.json`, `frozen-source-check.json` and `actual-page-{1,2,3}.json`.

Consumer wiring, larger/rolling history, continuous acquisition/coverage and current connectivity are future integration gates. Equivalent independent corroboration remains unavailable; separate production hosting and chain finality remain unverified. No account verdict, valid-oracle or live-admission authority is provided. No backend/program/SDK/runtime/vendor/owner edits, migration, network campaign, signing, chain action, listener, publication, deployment, commit or push occurred.
