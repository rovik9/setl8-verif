# BTC predecessor guard and GO runner v1

This additive implementation closes the missing cross-store cooldown guard identified in `docs/devnet-btc-readiness-2026-11-02.md`. It does not authorize acquisition. No operational config, operational store, control directory, GO file or context file was created. Actual acquisition remains pending Origin's guard review, genuine backend bridge/current deployed-market review and explicit human/Origin acquisition GO.

## Ownership and immutable foundation

New files are `verifier/predecessors.py`, `verifier/btc_burst.py`, `tools/btc_go.py`, `tests/test_predecessor_guard.py` and `tools/check_predecessor_guard.py`. All 31 accepted source/contract files and all 272 protected prior files remain unchanged. The new runner calls the accepted `service.run`, provider gate, transport, normalizer, archive export and observations replay. It adds no service, public listener, dependency, normalization rule, canonical input route, account verdict or chain action.

The guard is for cooperating verifier processes. Predecessor writers are fenced with their existing writer locks; the new runner has a separate exclusive global lock. It does not authenticate a privileged filesystem editor or prevent arbitrary unrelated software from using a provider. GO/context files are explicit caller-supplied review references, not cryptographic authorization, deployed-account attestation, signing permission or renewal of a purchase/authority grant.

## Inventory and cooldown preflight

Production inventory is fixed to these accepted actual stores and their anchored configuration/cutoff/chain identities, plus the one declared future owned store:

| Store | Required raw cutoff | Treatment |
| --- | --- | --- |
| `data/verifier-local` | 42 | Exact pinned legacy history; no migration or assumed empty cooldown table. |
| `data/verifier-correction-1` | 16 | Exact accepted WARP-retry prefix; corrected policy/projection required. |
| `data/verifier-normalizer-v2` | 8 | Exact accepted actual prefix; corrected policy/projection required. |
| `data/devnet-btc-on-demand-v1` | Absent for first Open; then bounded mutable owned prefix | Same declared store on Close/restart; configuration identity required. |

Manifest bytes are checked against the accepted hashes before deriving these pins. A pinned predecessor cannot silently acquire new history. A new actual store requires inventory/owner review, not omission or a new-directory fallback.

The guard discovers every `verifier.sqlite3` and orphan store WAL/SHM/journal/writer-lock location under the owned `data/` tree. Enumeration uses incremental directory iteration and is bounded to 256 directories, 4096 entries and 16 store locations. Symlinks, partial stores, missing registered stores, corrupt/unknown stores and unregistered actual stores refuse acquisition. Identifiable fixture stores are excluded from actual cooldown decisions only after consistent locked reads and configuration/path/hash checks. Busy or unreadable fixture state conservatively blocks an unknown inventory.

The runner's global lock and each discovered store's shared writer lock are acquired nonblocking in sorted path order. Failure does not wait or retry. Preflight requires empty/absent WAL and rollback journal before SQLite `mode=ro&immutable=1`; it never reads an uncheckpointed main database as though it were complete. SQL timeout is 50 ms, with a five-second preflight progress/time budget and bounds of 128 MiB per database, 256 captures per store and 32 MiB total raw bytes checked. Filesystem latency is not a hard real-time guarantee. Unfinished requests, running/uncertain sessions, normalization backlog, identity/cutoff mismatch or regressed receive clocks fail closed.

Every actual raw record is hash/sequence/chain checked. For each response, the unchanged `parse_cooldown` policy is reapplied to the exact retained headers; corrected envelopes must contain the same decision. The strongest per-provider decisions are compared with the entire durable projection, including trigger sequence and content. Deleted/missing/extra/forged projections are not interpreted as a clear provider. Manual review dominates, and longer deadlines cannot be shortened. Any active, manual-review, unknown or regressed-clock restriction blocks the launch without a network request. A pinned legacy history is allowed only if no raw response requires a cooldown decision; arbitrary missing tables are not an empty gate.

All predecessor shared locks and the global runner lock remain held through recording/export/result creation. A future owned store is inspected during preflight; its temporary shared lock is then released so the accepted service can acquire its exclusive writer lock. Its existing durable ProviderGate rechecks before each route. During each acquisition callback the guard checks clock direction and re-enumerates inventory; an unknown new store aborts. After the service closes, a nonblocking shared owned-store lock and empty-WAL check fence archive creation. A returned run cutoff must match the store cutoff, and successful responses must carry the current run identity and complete-body evidence. An interposed append causes refusal rather than an imported fallback sample.

## Exactly two separately armed attempts

`tools/btc_go.py` has two phases, `open` and `close`. Open requires an absent unused operational store. Close requires the successful Open result, exact prior owned cutoff/chain and the same reviewed account/context hash. A durable attempt receipt is written before starting the recorder. A failure consumes its phase slot. A process interruption leaves an uncertain consumed slot; this runner does not heal, erase, retry or create another namespace to bypass it. A third attempt is impossible through this fixed production namespace.

Each phase calls `run(cfg, 12, cycles=1)` with only GMX, one attempt per route, request timeout 5000 ms and connect timeout 3000 ms. The callback accepts only the exact two accepted route tuples in order: `/tokens`, then `/prices/tickers`; at most two actual calls per phase, four across both. It rechecks phase GO expiry and stop state before a request. Existing 403/429/Retry-After behavior may defer the next route and end with zero usable new prices. It never sleeps for the full supplied cooldown, changes host/alias/provider/route or substitutes the backend recorder.

The 12-second value is the accepted service's cooperative loop duration, not an absolute process SLA. In-flight request/transport cleanup, bounded SQL and full export verification add time. The existing 15-second observations verifier subprocess deadline remains. Provider/receipt age is checked after export; a slow run can honestly produce no ready candidate. No timer, scheduler or retry campaign is installed.

Production uses the exact proposed operational config in the earlier source-readiness report, including the fixed data directory, `providers=["gmx"]`, max attempts 1, 5s/3s request/connect bounds, 32 captures, direct application route and unchanged normalizer/catalog. `configuration()` compares the full loaded immutable identity and data path, so CLI callers cannot quietly relax bounds or change network policy. The configuration file remains absent until separately authorized preparation.

## Caller-reviewed context and phase GO

Context JSON has exactly the fields in `verifier.btc_burst.CONTEXT`, plus `account`, `account_config_sha256` and `review_evidence_ref`. The fixed tuple includes devnet genesis, P30 lev program/BTC market address, market `0`, symbol BTC, source `2`, the exact accepted feed, maximum age `15`, and explicit review flags for deployed market/rules and the genuine signed-intent bridge. These flags record caller review; the runner does not query a chain or independently prove them.

GO JSON has exactly these fields:

```json
{
  "format": "setl8-btc-acquisition-go-v1",
  "phase": "open",
  "approval_ref": "EXPLICIT_HUMAN_ORIGIN_ACQUISITION_APPROVAL_REFERENCE",
  "context_sha256": "SHA256_OF_CANONICAL_CONTEXT_JSON",
  "config_sha256": "REVIEWED_FULL_CONFIG_IDENTITY",
  "issued_ns": "ACTUAL_ISSUE_UNIX_NANOSECONDS",
  "expires_ns": "ACTUAL_EXPIRY_UNIX_NANOSECONDS"
}
```

This is a shape illustration, not a valid grant. Canonical JSON means the existing sorted-key compact `verifier.util.canonical` encoding. The issue/expiry must be canonical bounded decimal strings with `issued <= now < expires` and a lifetime of at most five minutes. The phase, configuration and context hashes must match exactly. Close requires its own explicit fresh phase GO; it cannot reuse Open's grant. Missing, future, expired, overbroad or mismatched files fail before operational-store creation.

Only after review and acquisition GO, the exact command boundary will be:

```sh
cd /Users/rovik/Documents/setl8-verif
PYTHONDONTWRITEBYTECODE=1 python3 tools/btc_go.py open \
  --config /Users/rovik/Documents/setl8-verif/config/devnet-btc-on-demand-v1.json \
  --go /PATH/TO/REVIEWED/OPEN_GO.json \
  --context /PATH/TO/REVIEWED/BTC_CONTEXT.json
```

The separately armed Close command changes the phase to `close` and supplies `CLOSE_GO.json`, with the same reviewed context/configuration. These commands have not been run. Do not bypass the wrapper with a bare fresh-store `python -m verifier record` command or rerun the historical `record_normalizer_v2.py`.

## Output and backend handoff

New control/output paths, all currently absent, are under `data/btc-go-control-v1/`: the global lock, immutable `open-attempt.json`/`close-attempt.json`, phase results and `open-evidence/`/`close-evidence/`. Each completed forensic export has `prefix/`, its separate sibling `anchors/prefix.sha256`, `observations.json`, `preflight.json` and `result.json`. A complete, new, exact, fresh BTC observation additionally produces `btc-evidence.json`. Existing outputs are never overwritten.

Results use `setl8-btc-burst-result-v1`. Exit 0 means `new_btc_recorded`; exit 2 means a completed attempt yielded no new usable BTC evidence; exit 1 means a guard/input/error refusal. No exit code means a trade or settlement succeeded. Integrity/unclean-store failures can retain raw operational evidence without a completed archive; they require review, never an admission fallback.

`setl8-btc-burst-evidence-v1` preserves the exact original sample and capture/metadata/anchor/config/normalizer provenance. Only a new ticker from the just-completed burst can qualify, following a new successful metadata response. Global/BTC issues, errors, cooldowns, duplicates, mismatched instruments/metadata, stale/future times, partial bodies or missing prices prevent candidate output. The raw original evidence is retained.

Freshness is checked against actual completion time with exact nanosecond source and verifier-receipt ages at most 15 seconds, source <= original receipt <= completion, and unchanged provider timestamp basis. No historical caller `--as-of-ns` is exposed by this runner. The fixture harness alone injects a controlled clock and a stub acquisition function; production CLI has no transport/clock override.

The evidence declares canonical unsigned source digest as 32 zero bytes. Raw/body/record/chain/manifest hashes remain separate. `backend_received_ns` is null: the genuine backend must record its actual receipt separately, preserve the original verifier receipt, recheck freshness and mapping, and apply the reviewed signed-intent/admission/clock/idempotency contract. This runner does not append canonical inputs, produce account verdicts, advance trading clocks, sign, publish or submit transactions. Unchanged prices cannot be nudged to reset last-price-change checks.

## Validation and remaining gates

`evidence/predecessor-guard-1/validation.json` records 27 focused offline regressions, standard-library-only imports, preservation checks, three new fixture anchors/read-backs and zero actual provider/RPC requests. The existing 74-test evidence is reused, not rerun. Fixture Open/Close used four stub calls; the active predecessor fixture used zero and created no owned store. All fixture outputs are labeled `fixture` and never count as actual acquisition.

Origin still needs to review this guard, obtain checked current deployed BTC Market/RuleSet/account context, approve the genuine backend bridge including actual receive time and canonical clock order, prepare the exact operational config, and provide explicit acquisition GO. No authority key use, purchase-grant renewal, deployment or chain action follows from this code review. Equivalent independent upstream corroboration and separate production hosting remain unverified.
