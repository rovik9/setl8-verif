# Interfaces required before account verification

No production Valid/Invalid decision is implemented or emitted. Health explicitly returns account-verdict unavailable. Matching price values, hashes, replaying this recorder's own normalizer, or a finalized lifecycle observation do not approve an account. The verifier has no keys, signing/submission client, custody, lifecycle mutation, holds/fails/bans or payout authority.

## Runtime and SDK owner handoff

The backend's accepted historical runtime is `2c70883ac805f02844530cab5989a98f769ef73e`; the accepted SDK is `0.1.0-dev.4`, profile `setl8-sdk-dev-v1`, development-source-only. This repository records those references but imports no canonical runtime, SDK or vendor implementation. The pending combined candidate is not accepted here. Nothing was re-exported, repinned or patched.

Required from Claude/runtime ownership:

1. A single reviewed combined runtime export and manifest with explicit supported API/format versions and compatibility vectors; the backend documents the intended reviewed API-v3 target, but it is not available as an accepted interface here.
2. Canonical time-ordered historical market/feed/status/configuration changes, proof identity and feed-remap/history rules. The current backend barriers must remain blocking until the public contract arrives.
3. Versioned complete deterministic checkpoint/restore and safe history/retention boundaries. Visible account snapshots omit internal queue/buckets/tracks/hash/nonces and cannot substitute.
4. Complete, deterministically sequenced, drainable outcomes beyond the current 256-detail refusal cap: nonce/intent identity, arrival/execution/trigger/completion/refusal reason, pending cancel/SL-TP and relevant lifecycle behavior. The recorder does not invent absent outcomes from journals.
5. Reviewed lifecycle trust/hosting preconditions, phase transitions/end behavior, frozen-execution correction, and the exact relation of authenticated chain evidence to runtime calls. Finality alone is not authorization.
6. Canonical account replay, archive/intents headers/codecs/hash/proof rules and cross-version test vectors delivered as supported immutable packages. The reference snapshots alone are not a production verifier distribution.

Required from SDK/deployment ownership: a compatible reviewed SDK profile for the combined runtime; final program IDs, source/features, admin/build profiles, cluster/genesis and independently verified binary hashes; exported layout/IDL provenance and final vectors. Existing source-only bindings cannot certify an actual deployment. Any future repin belongs to a separate reviewed migration preserving historical evidence.

## Backend read/export contract to agree

The service-contract document describes potential inputs, but there is no complete verifier-facing production handoff implemented by this milestone. Agree a versioned authenticated **read-only** exchange containing:

| Input | Exact information required |
| --- | --- |
| Immutable account origin | Account/trader/program/network identity; historical creation and constructor configuration/rules; config hashes, source proof/finality and supported compatibility profile |
| Complete ordered input stream | Original binary/canonical envelope bytes, input sequence and source/receive basis; ordering/admission policy and version; gaps, clock/tick boundaries; lifecycle/configuration observations, barriers and authorized delivery receipts; a fixed complete prefix and completeness anchors |
| Trader-signed intents | Exact original order bytes, account, nonce, original trader signature, signing-message domain/version; preserve intake duplicate/conflict evidence; login/session claims are insufficient |
| Journals and outcomes | Exact canonical encoded batches, hashes/sequence/previous hash, kind/reason, markets, archive/intents suffixes and required constructor headers; complete execution/lifecycle outcomes rather than partial UI status |
| Publication/finality evidence | Prepared job/message digest, exact submitted transaction identity, execution and finalized chain journal reconciliation, chain slots/block/genesis/code provenance, superseded/expired attempts and real finality boundary |
| Archive/history evidence | Fixed content-addressed release, separately anchored manifest, normalizer/config/source versions, complete retained raw evidence, input/journal linkage and deterministic replay parameters; omission/truncation flags must remain explicit |

The initial backend SQL result suffixes are not a complete independently reconstructible account archive. Backend-produced prices/archives remain backend evidence. They can be compared with independently acquired observations later, but may not become the independent recorder input.

## Independent input and comparison requirements

Before verdict work, establish actual separately controlled hosts/providers, network/failure domains and sufficiently equivalent underlying-origin inputs per market. Agree instrument/price-meaning mapping, authenticity, timestamp trust, coverage requirements and handling of unavailable corroboration. Decide timing/order/late-data policy through the runtime owner and reviewed integration, not this recorder's polling configuration. Provide replay/comparison vectors that exercise disagreement, missing evidence and unsupported versions. Define verdict semantics, evidence prefix/finality and authenticated publication separately without granting mutation/signing authority to the verifier.

Options remains outside launch scope. No options rules or implementation are introduced.
