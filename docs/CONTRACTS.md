# Recording, storage, operations and archive contracts

## Configuration and local authority

`setl8-verifier-config-v1` is validated by `verifier/config.py`. Configuration snapshots include the accepted 21-market identity catalog, explicit provider list, deployment labels, normalizer identity and all operational bounds. Canonical JSON SHA-256 excludes only the installation-specific data-directory path. Existing databases require the identical configuration identity. This allows byte-identical replay in a disposable directory without claiming that another host is independently deployed.

The runtime uses only Python standard-library modules and the public curl executable. It has no PostgreSQL/Solana/SDK client, signer interface, key configuration, account-evaluator input API, or lifecycle mutation route. Unknown configuration fields fail. Backend-repository paths and symlinks are rejected; fixture-only HTTP is restricted to loopback, excludes backend ports 55438/8788, and cannot be enabled through the actual recording CLI. Production transport routes/methods/request bodies are fixed public reads. The sole POST is Hyperliquid's read-only `/info` query. No backend/frontend service is restarted or reconfigured.

## Durable raw prefix

SQLite WAL with `synchronous=FULL` is the durability choice. A process-level exclusive writer lock prevents concurrent recorder/normalizer instances. A raw transaction allocates a monotonic `seq`, stores the exact retained entity bytes and header bytes, canonical capture envelope, request key, body/header SHA-256 and chain hash, and updates request completion atomically. The caller receives `(seq,chain_hash)` only after successful commit. A failure after a commit can leave acknowledgement unknown; retrying the identical key/content returns the same receipt, and conflicting content fails. A failed pre-commit write has no acknowledged receipt.

Each request has a durable `request_started` event before network acquisition. It includes provider, endpoint, route, operation ID, request ID and attempt. A response envelope retains method, exact request body as base64, start/receive wall-clock nanoseconds, monotonic elapsed nanoseconds, first observed response-byte time when available, HTTP status, encoding, Retry-After, bounded curl diagnostics, completion/error state, and source route/provider. Current transport also records request headers and its separate-pipe implementation identity. Header/body outputs are separated so informational responses, header terminators and trailers cannot be mistaken for JSON body bytes. Exact entity bytes means curl-decoded HTTP transfer framing; there is no content decompression (`Accept-Encoding: identity`), and encoded content is rejected by normalization. This is not packet/TLS-handshake recording.

On body/header limit or request interruption, the retained bytes are an explicitly incomplete prefix and are hashed exactly as retained. Any read failure excludes that response from price normalization. Earlier public-attempt records used the initial combined-header transport and retain its original envelope/error text; the second actual session exercises the final separate-pipe transport. Neither yielded price bodies.

The chain is domain-separated canonical JSON SHA-256 of sequence, request key, envelope SHA-256, body/header hashes, previous chain hash and configuration hash, beginning with 64 zeroes. Raw and result tables reject SQL update/delete through triggers. Raw reads validate retained bytes and their local chain link; archive verification traverses the whole prefix. These checks are not tamper-proof against an operator able to change the SQLite file and all locally retained anchors.

## Separate normalization and restart recovery

Raw persistence never depends on JSON parsing. A separate transaction consumes exactly the next raw sequence, emits one immutable result (including failures/control events), inserts sample/duplicate/time-conflict evidence, updates retained GMX metadata if usable, and advances `normalized_through` together. A failure rolls all those derived changes back while preserving the raw capture. There is no success cursor past a missing result.

`setl8-verifier-normalizer-v1:<sha256(normalize.py)>` identifies the independent parser plus this v1 storage annotation contract. The matching complete source hashes are retained in the fixture validation report. Re-normalization means deterministic read-only archive verification into a fresh disposable store, comparing every result byte/hash with the retained result. There is no overwrite/relabel path for old normalization outcomes. Future semantic changes require a new version and explicit migration or a new stream/store.

GMX token metadata is a prior raw capture with its own sequence/body/chain references; ticker identity must match its exact symbol/address. USD e18 is `floor((minPrice+maxPrice)*10^18/(2*10^(30-tokenDecimals)))`, constrained to positive i128. `updatedAt` must be an exact integer in the Unix-millisecond range and fit signed-i64 nanoseconds. The separate `timestamp` field is never substituted. HL/Kraken accept positive plain decimal strings with at most 18 fractional digits; floats, exponent strings, non-finite numbers, missing prices and ambiguous identities fail. Duplicate JSON keys fail. No floats enter price conversion.

Provider-time duplicates use `(instrument,provider_time,value)`. They retain every original raw receipt and refer to the earlier matching capture. Same provider time/different price and source-time regressions are explicit issues. Without provider time, each new receipt is a distinct observation even if its body/price repeats; tick duplication cannot be proven. No ordering/watermark/admission decision is inferred.

On restart, unfinished durable requests become `request_interrupted`: their exact completion and lost response are unknown. Runs without a durable stop receipt become interrupted. Normalization resumes from the committed cursor. Session starts retain the prior receipt time and explicitly unknown earlier coverage; session ends, retries, transport errors and operational failures remain evidence. No interpolation, historical reconstruction or implicit backfill occurs.

## Bounded operations and shutdown

| Resource | Default | Enforced boundary |
| --- | --- | --- |
| In-flight acquisition | One request, no background producer | Serial capture/commit/normalization before another request |
| Request total/connect | 8 s / 3 s | curl limits plus a parent deadline of total + 200 ms; kill/reap on timeout or stop; bounded process-exit grace |
| Response body / headers / stderr | 2 MiB / 128 KiB / 4 KiB | Bounded selector reads; retained incomplete prefix; no normalization on transport failure |
| Attempts/backoff | Two attempts, 1 s base, 10 s cap | Maximum configured attempts; no hidden curl retry or provider switch; 403 is not retried; long numeric Retry-After abandons the operation |
| Poll interval | 5 s | 1..300 s configurable; recording parameter only; next cycle does not prove market coverage |
| Normalization batch | 32 records | At most 100 configured; new acquisition stops if backlog cannot be drained within the bound |
| SQL busy/execution | 1.5 s | Busy timeout and SQLite VM deadline per transaction; no indefinite lock wait |
| Storage | 256 MiB combined main/WAL accounting, 20,000 captures, 32 MiB free reserve | Pre-acquisition/append reserve and SQLite page ceiling; stop on quota/space failure; no deletion/compaction policy |
| Health/inspection | At most 100 records; five latest run observations | Explicit recent-prefix scope and truncation flag; indexed/keyset access |
| Archive | At most configured captures (absolute ceiling 100,000) | Streaming JSONL/one bounded body at a time; verification also bounds lines, manifest/config and total serialized input |

There are no unbounded in-memory queues. SQLite metadata/sample indexes grow durably until the configured storage ceiling; retention and rotation are future operating policy. WAL checkpoints are passive and frequent; long-lived external SQLite readers are unsupported. They can pin WAL pages, after which the combined storage guard stops acquisition. Use CLI read-only commands, a local filesystem and a dedicated volume; network filesystems and production fault-domain separation are not certified.

Durations bound new acquisition, not an atomic wall-clock cancellation of disk fsync or OS/filesystem failures. Python/SQLite timeouts bound lock/VM work, but cannot interrupt a kernel/hardware I/O stall; this requires a host watchdog in deployment. SIGINT/SIGTERM stop the active curl, commit incomplete-response evidence, drain normalization, and commit the session-end/run-stop receipt. If storage is unavailable, no successful durable-stop claim is returned; recovery exposes the prior uncertainty. `health` reports bounded durable observations and diagnostic scope, never price freshness, full coverage, independently correct inputs or trading readiness.

## Archive contract

`setl8-verifier-evidence-prefix-v1` exports exactly sequences `1..N` and normalization through N. Immutable rows permit fixed-prefix reads while later captures append; no long SQL snapshot pins WAL. The staged directory is fsynced and renamed on completion, then a separately located new SHA-256 anchor is written. Partial staging directories are visibly named `.partial-*`; an export is usable only with its complete manifest and separately retained hash. Do not remove an incomplete staging directory without inspecting it.

- `config.json`: the exact configuration snapshot and file hash.
- `captures.jsonl`: ordered canonical records with request/envelope identity, raw/header/chain hashes, exact headers in base64, normalization outcomes and result hashes.
- `blobs/<sha256>.bin`: exact response-body bytes; content reuse does not remove receipts.
- `manifest.json`: format, config identities, fixed boundary, aggregate exact JSONL hash, chain tip, body count, evidence class and explicitly limited claims.

The read-back tool requires the separately retained manifest SHA-256 before trusting any archive metadata. It rejects corruption, altered/truncated/reordered/extra capture records, missing/extra blobs, symlinks, unknown files, unavailable normalization versions and mismatching deterministic results. This is evidence export/replay, not a full SQLite backup/restore: run operational state, locks and future account authority are not restored. Hash agreement verifies bytes under a supplied anchor, not provider authenticity, independent origin or an account verdict.
