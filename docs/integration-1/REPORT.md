# Read-only integration readiness result

Implemented `setl8-verifier-observations-v1`, a compact JSON observation/health interface over a separately anchored immutable prefix. It reuses existing archive integrity verification and deterministic normalizer replay. It does not open retained stores or perform public acquisition. The only changed pre-existing file is `verifier/__main__.py`, which adds CLI dispatch and compact output for this command. Existing normalizer, recorder, cooldown, store, archive, health and configuration code remains byte-identical to the accepted baseline.

The new implementation is `verifier/observations.py`; the schema is `schemas/observations-v1.schema.json`. The contract and executable operator steps are in `docs/integration-1/INTERFACE.md` and `SETUP.md`. Additional code consists of 14 focused regressions and two evidence/preservation helpers. No canonical backend, program, SDK, runtime, vendor or owner files were edited.

## Consumer behavior

The interface exports exact `price_e18` integer strings, market/feed/launch-source identities, provider/instrument and price meanings, provider time versus local receipt time, metadata references and capture/hash provenance. It retains missing Hyperliquid provider time explicitly. Health includes latest retained launch observations, last HTTP and launch-price successes, latest failures, complete bounded issue/gap counts, unfinished requests, historical session markers and provider-wide cooldown decisions.

The caller supplies a separately retained anchor. Every successful page verifies that anchor, configuration and raw hashes, capture sequence/chain and deterministic normalization. The command first stages bounded exact input bytes privately, so a source archive change during verification cannot change the consumed result. Each observation and event includes the exact record-line hash plus body/header/chain/normalization hashes. GMX's unchanged metadata reference identifies its prior token metadata capture.

Pagination covers capture events, including metadata and gaps. A cursor binds the archive manifest, evaluation time, age policy and page position. Health is complete for the entire bounded prefix on each page. Time/cutoff/policy mismatches fail; larger valid inputs fail rather than being truncated. All prices, timestamps, sequence numbers and counts remain exact decimal strings. Thresholds evaluate observed age; they are not canonical admission rules.

Limits are 256 captures, 4 MiB capture JSONL, 16 MiB aggregate archive bytes, 1..20 capture events per page, 1 MiB compact JSON stdout and a 15-second verifier subprocess timeout per page. Input staging has bounded file and byte counts; it cannot guarantee OS filesystem latency. Errors produce a nonzero exit and no successful stdout document. Replay/staging scratch is separate and removed after completion.

## Actual evidence and fixtures

No new public request, retry loop or scheduled acquisition campaign was performed. The actual-data demonstration reads the already accepted normalizer-v2 actual prefix, sequences 1..8, and its unchanged separate anchor:

`819ddac2aaf38448384886edf0578d09cffe5ac7dad934085b74f8f04ea84b04`

The three retained pages contain all **21 exact prior launch observations: 9 GMX and 12 Hyperliquid xyz**. Their samples are compared directly with archived normalization objects, including metadata references, exact price strings and raw record/hash provenance. At the retained evaluation time `1793472023679128000`, all 21 are correctly **stale**. The 12 Hyperliquid provider timestamps remain null. This is a consumer export of historical acquisition evidence; it is not a new acquisition or a current connectivity validation.

All three pages share identical cutoff, evaluation and health objects. Repeating each fixed query produced byte-identical canonical documents. Six page queries, including six complete archive verification/replays, took 307 ms in this local demonstration. This timing is an observation, not a performance guarantee. Files: `evidence/integration-1/actual-page-1.json`, `actual-page-2.json`, `actual-page-3.json` and `observation-validation.json`.

Separately, a new synthetic 11-capture prefix under `evidence/integration-1/fixture-prefix` contains synthetic metadata, 21 synthetic prices, a GMX 429/3600-second provider-wide cooldown, a deferral and session markers. It has `evidence_class = fixture`. Its explicit new store is `data/integration-observation-fixture`. Controlled evaluations demonstrate:

| Case | Market states | GMX cooldown view |
| --- | --- | --- |
| Recent observations with provider deferral | 21 incomplete: 9 deferred GMX, 12 absent provider timestamps | deferred |
| Evaluation two hours later | 21 stale | elapsed by wall clock |
| Evaluation before receipt | 21 incomplete | clock regressed |

The fixture manifest anchor is separate at `evidence/integration-1/anchors/fixture-prefix.sha256`:

`5f0d68b4fba5a272a31f5d33f763d1aeaa3f3c00da7b2e99da841205c5180b66`

Its exact raw hashes, normalization and deterministic replay verify successfully. The fixture is not counted as actual acquisition or an independent source.

## Validation and preservation

**74 tests passed with zero failures/errors:** 60 existing foundation/cooldown/normalizer checks and 14 new consumer-interface regressions. The focused tests cover exact retained values/provenance, fresh/stale/future boundaries, absent provider time, cutoff/time stability while a source store grows, cursor and parameter bounds, later failures and missing markets, unfinished requests, cooldown/manual-review behavior, context-only exclusion, raw/normalization/anchor corruption, source changes after staging, input/output/time bounds, read-only CLI input and schema shape/type constraints. The schema test checks the subset of schema features used here with a local standard-library test helper; it does not claim independent full JSON Schema implementation certification.

The existing runtime dependency audit still reports standard library only. Results were written explicitly to `evidence/integration-1/fixture-validation.json` and `.txt`; no historical validation result was overwritten. The new preservation helper was exercised separately after the test run and its source is included in the frozen source manifest.

Before editing, 273 pre-existing files were fingerprinted. The 272 protected files are byte-identical, including every accepted configuration, report, prefix, anchor, source release and all 16 retained database/sidecar/lock files. The prior CLI source and the rest of the 23 current source/config files were frozen at `releases/pre-observations-v1/`; their original hashes match. Its source manifest hash is:

`14913d0aea969a610a2f4f9a3e893353cb647e9008f9e37605e274fd7eb43933`

All seven previous archives were independently verified again with their matching retained source: the three original prefixes, correction-1 public failure and cooldown fixture, WARP retry and accepted correction-2 actual prefix. No configuration identity or prior result was changed. Detailed preservation and matching-version read-backs are in `evidence/integration-1/preservation-check.json`.

The 31 current source/config/schema/contract files are frozen at `releases/observations-v1/`. Its source manifest hash is:

`a1760876d6a4533639eccac7a098c498663a2caff164b4aaf08e61531df5fc4a`

The frozen release produced the exact same parsed observation document as working source and the retained actual page. The unchanged normalizer identity is `setl8-verifier-normalizer-v2:4b4ff3f8500176ecf4592bfdec97e75e64f8c6bfddc0a456ec52a10c22023b1f`. The schema SHA-256 is:

`de56011ddeefbe3ee440da46c36abe4a8e6c1797545b5a09cda2fb5b8daf376d`

`evidence/integration-1/final-audit.json` confirms no protected/source mismatches, seven matching-source archive replays, no active verifier recorder processes and empty observation/test/replay scratch directories. Graphify was updated **AST-only**, with 774 nodes and 1198 edges; no semantic extraction/API tokens were used. No production/backend service, public listener, transaction, signature, lifecycle action, deployment, commit or push was performed.

## Remaining integration gates

This milestone supplies the local process/schema boundary and operator instructions. Consumer wiring and policy decisions in backend/operator repositories are separate work. Prefixes beyond 256 captures require a reviewed bounded-window or rolling-history interface; this command deliberately refuses them. No continuous or after-cutoff coverage, current process liveness or new network availability was demonstrated. There is no new route or hosting assertion.

Equivalent independent corroboration remains unavailable and separate production hosting remains unverified. The recorder uses the same upstream GMX/Hyperliquid origins; replay and acquisition independence do not establish upstream independence. The caller-supplied hash anchor establishes local integrity/reproducibility, not a signature, external attestation or chain finality oracle. The output has no account verdict, valid-oracle claim or live admission authority.
