# Observation and health export v1

`python3 -m verifier observations DIRECTORY --anchor SEPARATE_ANCHOR` emits one compact JSON document to stdout. It consumes an immutable archive, verifies its separately retained manifest hash, and reuses the existing deterministic normalizer replay. It does not open a retained database, acquire prices, or start a service. The existing recorder, normalizer, store, health, archive and configuration implementations are unchanged.

The discriminator is `format = setl8-verifier-observations-v1`. The machine schema is `/Users/rovik/Documents/setl8-verif/schemas/observations-v1.schema.json`, identified by `urn:setl8:verifier:observations:v1`. Breaking field, unit, pagination or state semantics require a new discriminator/schema version. The schema carries the existing `provider-retry-after-v1` decision object without rewriting its optional policy fields.

## Consumer fields

| Field | Meaning |
| --- | --- |
| `scope` | Anchored archive input; no new public acquisition; recording only; no account, admission or valid-oracle authority. |
| `units` | Price and timestamp encodings. All prices, timestamps, sequence numbers and counts are decimal strings. `http_status` is a small JSON integer or null. |
| `cutoff` | Manifest anchor, raw prefix sequence cutoff, chain tip, captures/config hashes, exact normalizer identity, retained evidence class and verification outcome. |
| `evaluation` | Evaluation time and age threshold shared by the entire page sequence. |
| `health.markets` | Exactly 21 launch identities in pinned catalog order, latest retained launch observation, its provenance, state and reasons. |
| `health.providers` | Last HTTP success, last launch-price success, last response/error and retained provider-wide cooldown. |
| `health` diagnostics | Complete issue/kind counts through the bounded cutoff, acquisition error count, retained gap record count, unfinished requests and last session marker. |
| `page.items` | Ordered capture events, including metadata, price responses, failed requests, markers, issues and normalized observations. |
| `page.next_cursor` | Opaque continuation token, or null when this fixed prefix has been exhausted. |
| `bounds` | Enforced input, record, output and replay time limits. |

`sample.price_e18` is a positive exact integer string within signed i128 range: USD per instrument unit multiplied by `10^18`. Consumers must use integer/decimal arithmetic. GMX retains the accepted unsigned min/max arithmetic midpoint and token-decimal conversion, including floor rounding. Hyperliquid retains exact xyz `oraclePx`, never mark or mid price. No normalization is performed by this adapter beyond the existing verification replay; exported samples equal the archived normalization objects.

`market_id`, `symbol`, `feed_id` and `launch_source` are the pinned identities. Launch source `2` identifies GMX and `4` identifies Hyperliquid HIP-3 xyz. `sample.provider` and `sample.instrument` identify the actual source: GMX includes the exact metadata-selected Arbitrum token address; Hyperliquid includes the exact `xyz:` instrument. `price_meaning` is retained explicitly. If a prior archive contains Kraken, its observations remain context-only in the event page and never fill launch-market health or last launch-price success.

## Time and availability

Every timestamp is Unix nanoseconds encoded as a decimal string. GMX `provider_time_ns` derives from the accepted integer `updatedAt` milliseconds. Hyperliquid provider time remains null. `source_ns` equals provider time when present, otherwise local receipt time; `timestamp_basis` identifies that choice. Receive time never becomes an inferred provider timestamp.

`--as-of-ns` evaluates the whole fixed prefix at a caller-supplied time. It is an age evaluation, not a historical time filter; a cutoff can contain observations later than that time. With no supplied time, the first page uses the local wall clock. `--max-age-ms` defaults to 60000 and accepts 1..86400000. This is a consumer observation-age policy, not a canonical launch admission policy or independent freshness attestation. The same threshold applies separately to receive and provider time.

Age is `as_of_ns - timestamp`. Age exactly equal to the threshold is recent; greater age is stale. Negative age is `future`; null provider time is `unavailable`. An observation is `stale` when either known age is stale, `incomplete` when a clock is future or provider time is absent, and otherwise `recent_observation`. These states describe retained observations only.

A market is `unavailable` without a retained launch sample. A recent observation becomes `incomplete` if a later price-route response omitted that market or its provider has a recorded active/manual/regressed-clock cooldown. Its exact prior value and provenance remain visible. Provider timestamp absence and later-response gaps have explicit reasons. Older historical errors remain in the diagnostic counts even after a later success.

Overall health is `unavailable` with zero launch observations, otherwise `stale` if any market is stale, otherwise `incomplete` if any market is unavailable/incomplete or a durable request is unfinished, otherwise `recent_observations`. Market counts show partial availability alongside that aggregate state. `current_process_liveness` is always unavailable; continuous, between-poll and after-cutoff coverage remain unknown. A retained session end only establishes the historical stop marker.

Cooldowns are reconstructed from retained response decisions under the unchanged provider-wide policy. A later success does not clear a prior cooldown; a shorter cooldown does not replace a longer one; manual review dominates. The view reports `none_recorded`, `deferred`, `blocked_manual_review`, `clock_regressed` or `elapsed_by_wall_clock`, with the complete retained decision and triggering capture hashes. It is a wall-clock view of the archived decision. The actual recorder's persistent and session-monotonic gate remains authoritative for any future acquisition. This command cannot release or bypass it.

## Pagination, consistency and bounds

`--limit` is 1..20 captures per page, default 5. It limits capture events, not just price rows: metadata, gaps and stops stay visible. Each event has at most 21 normalized observations under the pinned normalizer. `health` describes the complete bounded prefix on every page and does not change when only the page position changes.

The continuation token binds `manifest_sha256`, `as_of_ns`, `max_age_ms` and `after_seq`. Subsequent calls use the same directory and separate anchor, with `--cursor` copied verbatim. Omit evaluation arguments to reuse the token values, or repeat them exactly. A different anchor, time or threshold is rejected. The page size may change. A new archive requires a new page sequence. Tokens are context identifiers, not authentication credentials or signatures; a caller can intentionally choose a different page position.

Before replay, the command checks a maximum of 256 captures, 4 MiB of capture JSONL, 16 MiB total archive input, 1 MiB per JSONL record and the existing per-file bounds. Directory enumeration is bounded and symlinks/extra files are refused. It copies those exact bytes into private scratch space under `/Users/rovik/Documents/setl8-verif/data/observation-scratch/`, verifies the staged archive with the existing verifier, and consumes the staged bytes. A source change after staging cannot alter a successful result. Scratch archives and replay databases are removed on return or error.

Each page repeats the full bounded verification, with a 15-second subprocess timeout. Timeout/failure kills and waits for that verifier and emits no successful observation page. Input staging is bounded by file/byte counts; OS filesystem latency is not a hard real-time guarantee. Compact JSON stdout including its newline is capped at 1 MiB; an oversized page is rejected and the consumer can request a smaller page. All input is bounded independently of the requested page size. Larger valid prefixes are refused rather than silently truncated. Long-running or rolling history export is an explicit future integration gate.

On error, the CLI exits nonzero, writes its existing bounded error object to stderr and emits no successful JSON page to stdout. Consumers must require a zero exit code and the supported format before processing a document. There is no pagination through partially verified input.

## Provenance and trust

Every event and last observation carries `seq`, request identity, body/header/chain/normalization hashes and `record_sha256` (SHA-256 of the exact archived JSONL line including its newline). GMX's unchanged `metadata_ref` points to the exact prior metadata capture/body/chain. The shared `cutoff` supplies the configuration, manifest, raw aggregate and chain tip binding for all references.

The anchor must be outside the archive directory and must match the manifest exactly. The caller must retain or obtain it through its chosen trust channel. A matching local hash and deterministic replay establish internal integrity and reproducibility; they do not establish a signature, independent upstream corroboration, separate production hosting, chain finality, live coverage, account validity or admission authority. The output declares these limits explicitly.

Only normalizer-v2 prefixes matching the installed exact normalizer identity and pinned catalog are accepted. Historical normalizer-v1 archives remain verifiable with their retained matching source releases. Their results/configuration identities are not reinterpreted or rewritten.
