# Milestone 1: independent recording and evidence foundation

Completed locally on 25 October 2026. Scope: the leveraged-trading launch only; options is outside scope. The target directory did not exist at initial inspection. All implementation, data and evidence were created under `/Users/rovik/Documents/setl8-verif`. Existing backend/SDK/canonical repositories were read-only references. No Git repository/remote, commit, push, deployment, automation or real private key was created or used.

## Delivered implementation

The service is runnable with `python3 -m verifier record --duration SECONDS`; its command surface also provides normalization recovery, bounded read-only health/inspection, fixed-prefix export and offline deterministic read-back verification. No scaffolding-only component remains in this milestone's recording path.

Python and SQLite were selected for exact arbitrary-precision parsing constrained to canonical integer ranges, dependency-free distribution, and a separate durable local storage engine. WAL/FULL commits preserve raw evidence before acknowledgement. Independent normalization commits results and progress atomically. A durable request-start record exposes acquisition interrupted before response commit. Process crash, storage failure, duplicate/conflict/gap evidence and shutdown semantics have focused checks.

The recorder owns its configuration and data directory; it opens no service port. Explicit deployment labels and immutable store identities support a later separately hosted deployment without implying one already exists. Network requests are bounded subprocesses, including DNS/SSL waits, with bounded body/header/diagnostic pipes, retries and backpressure. Storage quotas/reserves stop acquisition instead of silently deleting history. SQL timeouts do not certify OS/hardware I/O behavior; a production host watchdog and independent deployment remain future work.

The implementation has no backend-ingestion imports or copied normalization code, no backend price input, no PostgreSQL driver, and no account/runtime/SDK dependency. The standard-library import inventory is retained by the local gate. Only the exact accepted market/feed identity projection was retained from launch configuration; no challenge rules were recreated.

## Fixture validation

`python3 tools/check.py` passes **33 tests, zero failures/errors**, on Python 3.14.7, SQLite 3.53.4 and system curl 8.7.1. Machine-readable results, source hashes and the detailed test log are `evidence/fixture-validation.json` and `.txt`.

The checks cover:

- Exact e18/i128 parsing, GMX midpoint rounding/decimals/address identity and Unix-millisecond semantics; strict HL oracle identity with no mark/mid substitution; missing provider time remains null.
- Binary malformed bodies, duplicate JSON keys, raw receipt idempotency/conflicts, semantic duplicates, same-time price conflicts and regressions.
- Raw acknowledgement only after commit, rejected writes without acknowledgement, process death after a raw commit and before normalization, interrupted requests, uncommitted-write rollback, and normalization/result/cursor atomic rollback.
- Exclusive writer contention, database busy timeout, storage reserve/capture/body limits, one in-flight request, bounded retry count and long Retry-After without provider evasion.
- Slow partial responses, unavailable local endpoints, exact body-size boundaries, redirect refusal, informational headers/chunked trailers, fixture-label isolation, and SIGTERM interrupt/stop receipts.
- Fixed-prefix replay despite later appends; separate anchor requirement; corruption, modified derived prices, truncation/reordering, unexpected files, symlinks, immutable-table guards and raw-envelope chain rejection.
- Read-only operational access, prohibited backend paths/ports, no external runtime imports and no configuration surface for keys/database URLs/transaction authority.

Tests use isolated disposable directories, local HTTP servers and synthetic records. A separately retained synthetic example archive at `evidence/fixture-prefix` contains 16 evidence records: usable metadata/prices, duplicates/conflict, absent provider timestamps, malformed/partial data and a recovered unfinished request. Its config explicitly says `evidence_class=fixture`; it is never counted as actual acquisition. `evidence/fixture-readback.json` confirms matching deterministic replay.

## Actual-provider attempts

Two bounded foreground recording sessions ran on this laptop, both stopped with durable receipts:

| Session | Local time (IST) | Recording request | Durable result |
| --- | --- | --- | --- |
| First | 18:37:23–18:37:58 on 25 October 2026 | 35 seconds, at most two cycles | Raw/normalized prefix 27; ten failed response attempts |
| Final transport | 18:41:04–18:41:21 on 25 October 2026 | 15 seconds, at most one cycle | Combined raw/normalized prefix 42; five additional failed response attempts |

The second session demonstrates the documented bound: an in-flight request can finish after the acquisition-duration cutoff. Across both sessions there were **15 attempted responses, zero successful HTTP responses and zero normalized prices**. GMX token/ticker endpoints, Hyperliquid xyz info and Kraken spot ticker were attempted in the first session. All attempts timed out during SSL connection establishment. Raw failure bodies are empty bytes with exact empty-body hashes; timing, endpoint, request identity and error diagnostics remain durable. There is no fabricated provider time, successful source claim or live price result.

`evidence/actual-validation.json` retains the individual request errors, exact run boundaries, final health, unchanged reference fingerprints and read-back outcomes. Normalization reached 42/42 with backlog zero. Acquisition unavailability is not resolved by successful fixture decoding.

## Verified retained archives

| Evidence | Fixed prefix | Separately retained manifest SHA-256 |
| --- | --- | --- |
| Actual attempt 1 | 1..27 | `a035d65dfea582edb8c2be1e876510e54f1fe01a0f88fb3d57daa3e12e6d4299` |
| Actual final combined prefix | 1..42 | `cd9a7dc3a1ce2d8ea7b8bcdf1de4011344d02504ad3d63af820ab6c2f3e8a2ca` |
| Synthetic review fixture | 1..16 | `608ae7aff48581db0a8e6661581a0d5f7bc03a7cc7b9782d4e37f6bd854c3a0b` |

All three archives matched raw/chain/config/result integrity and deterministic replay in a disposable store. Anchor files are in `evidence/anchors`, outside their archive directories. They remain on this laptop; copy the hashes to independently controlled storage for a stronger trust boundary. These are recording-evidence checks, not provider authenticity, full database restoration, market coverage or account approval.

## Independence and integration gaps

Separate software and acquisition are implemented. Separate production host/failure domain and network/provider deployment are unverified. Direct GMX and Hyperliquid acquisition still share the backend's ultimate configured sources. Kraken observations are a separately labeled spot instrument/price meaning and cannot replace launch oracle prices. Equivalent independent corroboration is marked unavailable for **all 21 markets**. This conservative state also covers markets with no researched/publicly accessible equivalent independent mapping. See `PROVIDERS.md` for every market's mapping and official references.

Successful actual-provider decoding, representative weekday/open/close measurements, timestamp/authenticity/coverage requirements, equivalent independent sources, a separate production host/network and an externally controlled anchor still need validation. Storage rotation, remote replication/backup, production service management/host watchdog, and licensed redistribution arrangements are not implemented by this local milestone. No production trading/admission delay or price-agreement tolerance was chosen.

`FUTURE_INTERFACES.md` lists the exact outstanding runtime/backend/SDK contracts. Account replay/verdict work must wait for the reviewed combined runtime export and compatible SDK, complete outcomes/lifecycle contracts, full ordered evidence inputs and approved independent-input requirements. Historical accepted runtime `2c70883...` and SDK `0.1.0-dev.4` / `setl8-sdk-dev-v1` remain unchanged. Live trading admission and automatic lifecycle application remain disabled in their owning services; this repository has no authority to enable them.

## Handoff artifacts

Setup: `README.md`. Provider/independence mapping: `PROVIDERS.md`. Recording/storage/export/operational contracts: `CONTRACTS.md`. Integration blockers: `FUTURE_INTERFACES.md`. Concise origin-chat message: `ORIGIN_HANDOFF.md`. Evidence and anchors are retained under `evidence/`; actual SQLite state remains in `data/verifier-local` and has not been reset.

The graph was generated/updated using `graphify update .` in this repository only (AST extraction, no semantic API). The reference file fingerprints match initial inspection; accepted configuration/spec bytes were also checked against their historical Git revision without export, build or modification. Temporary recorders and test servers are stopped; no unattended recorder or recurring task remains.
