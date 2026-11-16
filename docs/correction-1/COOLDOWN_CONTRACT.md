# Durable provider cooldown contract

Correction to milestone 1, 26 October 2026. Original milestone reports and evidence remain unchanged. The current recording configuration is `config/correction-1.json`, format `setl8-verifier-config-v2`, with a new data directory. The price parser and its normalizer identity are unchanged.

## Scope and durable boundary

Policy `provider-retry-after-v1` applies to the canonical provider identity: `gmx`, `hyperliquid`, or `kraken_context`. A GMX response therefore gates both token metadata and tickers, including any future hostname under the same provider. Hyperliquid gates all its routes. Configuration rejects provider aliases and arbitrary endpoint fields. There is no automatic hostname, provider, proxy or source fallback.

The cooldown parser reads the complete retained final response-header block, never the transport's bounded `retry_after` display preview. The raw header bytes remain in the capture's header BLOB and archive. A bounded decision in the capture envelope identifies provider/scope, receive time, parsed forms/deadline/reason, header SHA-256 and each raw value's SHA-256/length/preview. Large raw values are not copied into an unbounded envelope; they remain fully available in the raw headers.

`Store.append` computes that decision deterministically from retained bytes and immutable configuration. The response capture, request-completion receipt and effective provider-cooldown projection commit in **one SQLite transaction before acknowledgement**. Failure of the projection rolls back the response/completion too. A crash after response commit and before normalization still leaves the provider blocked. A supplied decision that disagrees with the raw header is rejected, including during archive replay.

`provider_cooldowns` retains the strictest active decision for each provider, with the triggering capture sequence. Later responses cannot shorten an existing deadline or clear a manual-review block. The acquisition loop checks the durable gate before each provider, route and retry. Recovery reopens the same projection before any network call. Gate reads validate the projection against the referenced raw capture and chain link.

## Interpretation

[RFC 9110 §10.2.3](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3) defines nonnegative delay-seconds or an HTTP-date. The parser accepts IMF-fixdate, obsolete RFC850 and asctime forms, with UTC semantics and the RFC850 two-digit-year rule; see [§5.6.7](https://www.rfc-editor.org/rfc/rfc9110.html#section-5.6.7). Syntax, calendar and weekday inconsistencies are not guessed.

| Supplied evidence | Decision |
| --- | --- |
| Representable decimal delay | Receive wall time + exact integer seconds, with a minimum configured cooldown floor |
| Valid HTTP-date | Absolute UTC deadline, with the same minimum floor |
| Past date or zero | At least `minimum_cooldown_ms` (default 1 second); never an immediate retry through another route |
| Several valid Retry-After fields | Latest deadline wins |
| Very large numeric value | Values beyond signed-i64 Unix-nanosecond deadline range create `blocked_manual_review`; never fall back to short retry, wrap, float or truncate |
| Many leading zeroes | Strip zeroes before bounded integer conversion; `000...120` remains 120 seconds |
| Malformed, non-ASCII, folded, ambiguous, excessive duplicate, or incomplete supplied header | Durable `blocked_manual_review`, no expiry inferred |
| 429 without Retry-After | Durable conservative default of `missing_retry_after_ms` (default 60 seconds) |
| 403 without Retry-After | Durable manual-review block; no route or host evasion |
| No Retry-After and ordinary transient transport/5xx failure | Existing bounded retry/backoff policy; no fabricated server cooldown |

All supplied Retry-After fields are honored regardless of HTTP status, including successful responses. A response can produce valid retained prices while deferring subsequent acquisition. Unrepresentable or ambiguous dates, including unsupported leap-second conversion, remain blocked for review. A manual-review block has no automatic clearing API in this milestone. It means no provider contact, not an indefinite sleep.

## Clock, duration and shutdown

Deadlines persist as decimal-string Unix nanoseconds. Their cross-restart interpretation assumes a reasonable local UTC clock; no trusted external time attestation is claimed. During a session, the gate also retains a monotonic remaining-time floor, so a forward wall-clock step cannot prematurely erase a cooldown. A clock behind the decision's recorded receive time defers conservatively. Deployment must maintain trustworthy UTC across restarts; copying this store does not prove clock or host independence.

The loop **does not sleep for Retry-After**. It records `provider_acquisition_deferred` with the active decision, trigger sequence, scope, deferred routes and observation time, at most once per provider per polling cycle. Other providers can continue. Normal bounded polling and the recording-duration deadline govern subsequent checks. SIGINT/SIGTERM interrupt the normal wait, and duration expiry ends acquisition even if the cooldown lasts years or requires manual review. Operational evidence remains subject to the existing storage/capture quotas; there is no silent history deletion.

Cooldown authority belongs to this verifier store and canonical provider identity. Do not discard the store, rename a provider, change a hostname or create another store to evade a retained block. This milestone adds no cross-host/distributed cooldown coordinator. The new correction store did not need a throttle migration: all original actual attempts ended before HTTP and contained no Retry-After headers.

## Controlled-clock validation

The corrected suite has 52 checks: the 33 existing foundation/transport checks and 19 new cooldown regressions. New checks cover multiple cycles, restart before and after expiry, process death after committed response/before normalization, all three HTTP-date forms, numeric/very large/leading-zero/past/malformed values, duplicates/folding/incomplete headers, missing-header policy, clock movement, route-hostname changes, alias rejection, atomic rollback, deterministic archive replay, duration expiry and shutdown while deferred.

`evidence/correction-1/cooldown-fixture` retains 18 explicitly synthetic records across three polling cycles and a two-cycle restart. Only two simulated acquisition calls occur: GMX numeric throttle and Hyperliquid HTTP-date throttle. All later calls are deferred. No network request was made by that fixture. Its anchor and read-back result are separate from actual acquisition evidence.
