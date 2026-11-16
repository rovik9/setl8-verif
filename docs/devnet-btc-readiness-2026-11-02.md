# BTC actual-devnet feed readiness: source-only design

This is a read-only readiness review for one bounded BTC Market/Close demonstration on actual devnet. It is not acquisition GO, trading admission, a chain action or practice acceptance. No implementation/configuration was changed, no new provider/RPC request or test campaign was run, and no keys were read. The accepted standalone foundation and observations-v1 contract remain fixed.

## Identity and current public descriptor

The verifier catalog, backend's pinned launch file and current owner's launch file agree exactly:

| Field | Expected value |
| --- | --- |
| Market / symbol / class | `0` / `BTC` / `6` |
| Launch source / provider | `2` / `gmx` |
| Feed ID | `c9970690cb8f84ccf28015018833aa73ca3566177b52a85ab6f18593e45f65c8` |
| Maximum source age | `15` seconds |
| Status / session | `1`; all-week session `[0,10080]` |
| Current public P30 market address | `8VeHbnGd9jShAcj6MuxAWj1jrKZDKAnTTjNyU2138YNg` |
| Devnet genesis | `EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG` |
| P30 lev program | `HmkvQfgCMnihGzdZE1FTKVacZN76JS9bfEu2QBJBAdvY` |

Both full launch files have SHA-256 `a498c609e06a9980ef890f9e1cb1a0ad73c7974e8fe63f08bfe51e9cd15a3b1e`. The verifier identity projection remains `b4f4a144eeeb018fcbc38b488eb1df19c4d57a81a8577844f3973c73ac6ac18c`. No feed-ID derivation, market remapping or source substitution is needed in these static files.

The current public owner descriptor `/Users/rovik/Documents/setl8-lev-trading/handover/devnet-deployment.json` reports generation `2026-11-02T12:25:35Z`, slot `517854253`, and SHA-256 `d6272ac2e7f84fcdb904490bf1c9935de117313f0771a56ceee86365363651fd`. Its BTC entry contains only address, ID, class and symbol. It omits the decoded market's feed, maximum age, status and sessions. Those fields cannot be certified as current deployed values from this manifest alone. The source driver reads them from launch.json when constructing markets, but source intent is not a fresh account observation.

The accepted SDK P30 descriptor remains `077ff530b2e8b48e676622dd1d5b1369e9c99d5c3ddcd8e5e7edd315783bd6b6`. Its historical `ownerDeploymentJsonSha256` is `ccce15b4f0d25b5e6a93c43813f0d553cae4c02ea6cd702de54c3ea5aa4ecf54`, which differs from the current owner document. This is an observed document-provenance change; it is not evidence that the BTC feed changed. No descriptor was rewritten or adopted. Origin/backend must reconcile the current public deployment evidence under their reviewed context and obtain a checked decoded BTC Market/RuleSet snapshot before GO. On-chain Market does not carry the local RulesCfg.source field; source 2 must remain bound by the reviewed catalog/feed identity.

## Already accepted real GMX evidence

The accepted actual prefix and separate anchor remain:

`/Users/rovik/Documents/setl8-verif/evidence/correction-2/actual-prefix`

`/Users/rovik/Documents/setl8-verif/evidence/correction-2/anchors/actual-prefix.sha256`

Manifest hash: `819ddac2aaf38448384886edf0578d09cffe5ac7dad934085b74f8f04ea84b04`.

Its BTC normalization object is unchanged:

| Field | Retained value |
| --- | --- |
| Ticker capture | `5` |
| Price e18 | `80484277930100447500000` |
| Provider/source time ns | `1792959499232000000` |
| Verifier receipt time ns | `1792959499771771000` |
| Instrument | `gmx:arbitrum:0x47904963fc8b2340414262125af798b9655e58cd` |
| Metadata capture / decimals | `3` / `8` |
| Ticker body SHA-256 | `9277e5c4b2e5d177ab5dec0327d36bfe7f2e269f56cb03b2381c14f1bed13f8d` |
| Metadata body SHA-256 | `e7bae438c065e63cdda882bb8df7865543fbc8e6a3f0a071fbfab5080775ad90` |

The accepted token metadata itself marks this GMX token `synthetic: true`; that describes the upstream instrument, not manufactured verifier data. The price came from an actual retained HTTP response. No historical sample is eligible as fresh data for the new demonstration.

Exact normalizer identity: `setl8-verifier-normalizer-v2:4b4ff3f8500176ecf4592bfdec97e75e64f8c6bfddc0a456ec52a10c22023b1f`. It first reads actual `/tokens`, matches exact `BTC`, validates its token address/decimals, then matches the ticker's exact symbol and address. It computes `floor((minPrice + maxPrice) * 10^18 / (2 * 10^(30-decimals)))`. Integer `updatedAt` milliseconds become source/provider nanoseconds; the separate ticker `timestamp` is not substituted. These semantics remain unchanged.

Future real responses must use the same accepted meanings. A conflicting BTC instrument/metadata identity must be retained and escalated, not silently remapped. Hyperliquid and Kraken cannot replace the BTC launch feed. A failed verifier request must not trigger another recorder/hostname/provider as a cooldown escape.

## Exact consumer boundary and missing admission contract

The accepted boundary is `setl8-verifier-observations-v1`, with schema `/Users/rovik/Documents/setl8-verif/schemas/observations-v1.schema.json` and SHA-256 `de56011ddeefbe3ee440da46c36abe4a8e6c1797545b5a09cda2fb5b8daf376d`. It supplies recording evidence only. Its `recording_only`, `live_admission_claim=false`, absent account verdict and unverified finality/independence fields must remain unchanged.

Backend `crates/ingestion/src/delivery.rs:9` currently accepts `synthetic_test` only. `SERVICE_CONTRACTS.md` explicitly provides no network sample/tick/drain route. Therefore there is no accepted live verifier-export-to-actual-account admission adapter today. Relabeling the stream as synthetic, enabling the practice connector for a paid account or using an arbitrary manual input key would not establish the requested actual path.

The proposed finite importer must preserve the complete original observation and its manifest/config/normalizer identity, sequence, record/body/header/chain/normalization hashes and GMX metadata reference. It must bind an explicitly reviewed actual account/configuration hash and the specific new burst/run/ticker capture, and durably record admit/reject plus the ordered-input receipt atomically and idempotently. A repeated archive/capture must reconcile the original receipt; conflicting content must stop. Do not select an old successful sample after a failed new burst.

The canonical numerical mapping is:

| Export / context | Proposed canonical use |
| --- | --- |
| `sample.market_id` | checked `Input::Sample.market = 0` |
| `sample.price_e18` | exact parsed signed-i128 `Input::Sample.value`; no float or second price conversion |
| `sample.source_ns` | exact `Input::Sample.ts_ns`, preserving provider milliseconds-derived time |
| `sample.launch_source`, `feed_id` | exact equality against the immutable account RulesCfg source/feed; these are not free-form Input::Sample overrides |
| Original `sample.recv_ns` | retain as `verifier_receive_ns` in provenance, unchanged |
| Backend's actual receipt/admission time | separately record `backend_received_ns`; proposed `Input::Sample.recv_ns` because canonical evaluator defines it as **its own receive time** |
| Canonical `Input::Sample.digest` | all 32 zero bytes for unsigned source 2; body/record/manifest hashes remain separate provenance and must not be inserted here |

The receive-time mapping is a proposed new importer contract for backend review, not an existing API. Copying the old verifier receipt as the current evaluator's receive time could make an old sample pass the canonical stale-at-receipt test; overwriting the original verifier receipt would falsify provenance. Both timestamps must remain distinct and the backend must check age again on its actual clock.

Use the actual market's 15-second bound, not observations-v1's default 60-second display policy. The conservative proposed importer checks exact nanosecond provider age and receipt age at backend admission and again before processing, with future/regressed clocks rejected and no caller-controlled historical `--as-of-ns` used as a freshness authority. Canonical future-sample, stale-sample, source-order, per-market timestamp, session/status, quantity and stale-on-last-price-change checks still apply unchanged. A refreshed receipt or unchanged price does not reset the runtime's last-price-change time.

The backend must review one finite single-BTC ordering/clock plan for signed Market, actual Sample, Tick, signed Close and canonical Drain. Samples advance the canonical source-second clock; tick closes earlier seconds. Advancing the clock beyond a later-arriving provider timestamp can cause `OutOfOrder`; neither timestamp may be rewritten to avoid it. No production reorder window or unsupported runtime refusal/outcome policy is being supplied by this design. The runtime's own e18-to-e12 floor conversion remains its responsibility.

## Minimal on-demand acquisition plan, only after GO

Prefer two separately armed single-cycle bursts: one when the actual Market bridge is ready, one when the actual Close bridge is ready. Each burst is at most two provider requests: accepted GMX `/tokens` followed by `/prices/tickers`, one attempt each. The second burst reuses the same new operational store and its durable gate. Do not leave a scheduler or retry loop running while deployment or wallet interaction is pending. Further bursts need fresh concrete scope; no success is guaranteed.

After review/GO, create a **new** operational config at `/Users/rovik/Documents/setl8-verif/config/devnet-btc-on-demand-v1.json` and a **new** directory `/Users/rovik/Documents/setl8-verif/data/devnet-btc-on-demand-v1`. They do not exist as part of this design. Proposed config:

```json
{
  "format": "setl8-verifier-config-v2",
  "data_dir": "/Users/rovik/Documents/setl8-verif/data/devnet-btc-on-demand-v1",
  "normalizer_version": "setl8-verifier-normalizer-v2",
  "evidence_class": "actual_public_acquisition",
  "host_failure_domain": "local-laptop-unverified",
  "network_provider": "host-route-unverified-at-start",
  "network_route": "direct",
  "curl_executable": "/usr/bin/curl",
  "providers": ["gmx"],
  "request_timeout_ms": 5000,
  "connect_timeout_ms": 3000,
  "max_attempts": 1,
  "interval_ms": 5000,
  "max_captures": 32
}
```

The full pinned catalog remains unchanged; GMX may normalize all nine GMX assets, but the finite importer selects only BTC. Aggregate health will be incomplete because Hyperliquid was not requested. It must not be used as an all-market admission shortcut; the importer checks the new BTC event, its market/provider state and all relevant global/BTC issues. Other retained observations remain evidence only.

**Missing launch guard:** the existing gate is durable within a store. Creating a new directory must not reset an active provider restriction from an earlier directory. Before any new request, a reviewed launch guard must enumerate prior actual stores, acquire their writer locks in a fixed order without waiting indefinitely, require a consistent read (an immutable read only if WAL is empty), verify retained cooldown decisions and refuse active/manual/regressed-clock blocks. Hold predecessor locks through the bounded run. Include the new operational store on later invocations; allow only the one declared operational store. A busy writer, inconsistent WAL, missing/uninterpretable predecessor state or active provider block means no request. Do not copy a decision without its raw trigger/chain provenance or clear an old gate.

The accepted `tools/record_normalizer_v2.py` shows this preflight pattern, but is hard-coded to old paths, already refuses its retained outputs, and must **not** be rerun or patched for this purpose. A new narrowly reviewed guard/preflight path is a concrete missing implementation after design review. A bare new-store `record` command does not provide that cross-store protection by itself.

During this read-only review, the two corrected actual stores were briefly shared-locked and read with SQLite `mode=ro&immutable=1` only after confirming empty WALs. `data/verifier-correction-1` has raw prefix 16 and `data/verifier-normalizer-v2` has prefix 8; both currently have empty cooldown tables. This snapshot is not GO and must be rechecked under the held guard at acquisition time. Original legacy actual history and any later authorized operational store must also remain in the declared predecessor inventory; synthetic fixtures must not be mistaken for actual provider restrictions.

The legacy `data/verifier-local` store was also shared-locked and read with empty WAL: prefix 42, fifteen response records, no 403/429 responses and no retained Retry-After header. Its old schema has no cooldown table. The new guard must recognize that specific verified legacy history explicitly, rather than treating arbitrary missing tables as an empty cooldown. Any later/changed legacy response or unknown store state needs review; no old schema/configuration/result is migrated or rewritten.

Once the config, predecessor guard and actual backend consumer are reviewed and acquisition GO is received, these are the **existing CLI payloads**, not commands executed in this review:

```sh
cd /Users/rovik/Documents/setl8-verif
PYTHONDONTWRITEBYTECODE=1 python3 -m verifier \
  --config /Users/rovik/Documents/setl8-verif/config/devnet-btc-on-demand-v1.json \
  record --duration 12 --cycles 1

PYTHONDONTWRITEBYTECODE=1 python3 -m verifier \
  --config /Users/rovik/Documents/setl8-verif/config/devnet-btc-on-demand-v1.json \
  export /Users/rovik/Documents/setl8-verif/evidence/devnet-btc-on-demand-v1/open-prefix \
  --anchor /Users/rovik/Documents/setl8-verif/evidence/devnet-btc-on-demand-v1/anchors/open.sha256

PYTHONDONTWRITEBYTECODE=1 python3 -m verifier observations \
  /Users/rovik/Documents/setl8-verif/evidence/devnet-btc-on-demand-v1/open-prefix \
  --anchor /Users/rovik/Documents/setl8-verif/evidence/devnet-btc-on-demand-v1/anchors/open.sha256 \
  --limit 20 --max-age-ms 15000
```

The `record` payload must run inside the predecessor guard; do not execute it alone as a bootstrap workaround. For the separately armed Close burst, reuse the same config/store and use new `close-prefix`/`anchors/close.sha256` output paths. Both prefixes must be retained, anchored and verified. The first full-success burst normally has six raw records, two successful responses and nine GMX samples; the second normally extends that prefix to twelve. Exact measured counts/cutoffs, not these expectations, govern export and admission. Export already checks a fully normalized cutoff; observations performs full deterministic read-back.

`--duration 12` is the service's cooperative loop duration, not an absolute 12-second process SLA. Each in-flight request has its own 5-second deadline plus bounded transport cleanup, and SQL operations have bounded deadlines. The bridge must budget actual completion/verification time and reject samples that become stale. SIGTERM uses the existing stop path; a forced/crashed run remains uncertain and must recover durably before any export/admission claim. No Retry-After-duration sleep is added.

The unchanged transport uses only its explicit `/usr/bin/curl`, disables curlrc/inherited proxy/credential/custom-CA settings, uses normal certificate/hostname verification, refuses redirects and uses only the accepted hostname. A host tunnel such as user-enabled WARP is distinct from an application proxy and does not establish host/network independence. Current route availability has not been tested. Timeout/TLS/identity/parse failures retain evidence and abort the finite price leg.

403/429 and supplied Retry-After remain subject to `provider-retry-after-v1` before every route and later cycle/restart. Numeric and valid HTTP-date values are supported; huge/unsafe values remain conservatively blocked. Missing 403 Retry-After requires manual review; missing 429 uses the retained conservative default. Defer/end the burst, without another hostname, alias, provider, route or new directory as an escape. A failure never authorizes manufactured or historical replacement prices.

## Acquisition GO dependencies

1. Origin/backend review of a concrete actual signed-intent/admission/clock/idempotency bridge and its exact receive-time/provenance contract. Existing synthetic delivery and practice paths remain ineligible.
2. Checked current devnet market/config/RuleSet/account context matching the declared program/genesis, BTC address/feed/status/session/max-age and actual account rules. Source/document drift is reconciled by owners, not by the verifier rewriting pins or mappings.
3. Reviewed new operational config/output paths and predecessor-aware provider guard, with finite Open/Close burst scope and current route declaration. No acquisition is started until explicit GO.
4. Backend/signer lifecycle, publication, eligibility and actual settlement gates are owned elsewhere. An honest BTC Market/Close using real prices can have either economic result and does not itself establish challenge-pass or payout eligibility. The mock-oracle rehearsal's generated/nudged prices cannot be used to guarantee those outcomes or relabeled as GMX acquisition.

All 31 accepted current source/contract hashes still match the frozen observations-v1 release. No normalization rewrite, new dependencies, migrations, runtime/vendor/SDK edits, service start, account verdict, chain finality claim, signature, submission, deployment, commit or push was made. Existing 74-test evidence remains historical; this source-only review did not repeat it. Equivalent independent corroboration and separate production hosting remain unverified.
