# GMX metadata normalizer v2 and successful launch acquisition

26 October 2026, Asia/Kolkata. The GMX response-shape mismatch is corrected under a new normalizer identity. A fresh bounded actual recording returned HTTP 200 for all three required routes and normalized **nine GMX prices plus twelve Hyperliquid xyz prices**, covering all 21 configured launch markets. The new prefix verifies and replays deterministically. This is the implementation/acquisition result for origin review, not a production deployment or independent-corroboration attestation.

## Parser change and version boundary

The retained actual `/tokens` response in `evidence/warp-retry-20261025T200211Z-875000` is `{"tokens":[...]}`, with 131 entries. Its SHA-256 is `e7bae438c065e63cdda882bb8df7865543fbc8e6a3f0a071fbfab5080775ad90`. Normalizer v1 expected a top-level array and durably rejected the wrapper. Those original outcomes remain unchanged.

Normalizer v2 accepts the observed object with exactly the `tokens` key and an array value. It also explicitly retains the legacy array form. Unknown/ambiguous wrapper fields, missing/wrongly typed arrays and duplicate JSON keys fail. Matching remains exact by launch symbol, token address and valid integer decimals. An ambiguous symbol is excluded and produces evidence; addresses, floats/booleans/invalid decimals and case aliases do not become prices.

No price or time meaning changed: GMX remains the exact integer-floor min/max arithmetic midpoint scaled using token decimals, with `updatedAt` interpreted as integer Unix milliseconds and no substitution of `timestamp`, median price or oracle-decimal fields. Hyperliquid still uses only exact `oraclePx`; absent provider time remains null with explicit receive-time basis and freshness limitations.

The new identity is:

```text
setl8-verifier-normalizer-v2:4b4ff3f8500176ecf4592bfdec97e75e64f8c6bfddc0a456ec52a10c22023b1f
```

`config/correction-2.json` explicitly selects that version, with a new store at `/Users/rovik/Documents/setl8-verif/data/verifier-normalizer-v2`. Operational configuration format stays v2 and the previously accepted provider-cooldown policy is unchanged. The current CLI defaults to this new configuration. No old store/config identity or normalization result was updated in place. Current v2 verification refuses a v1 normalizer identity; matching frozen v1 source remains available for all earlier archives.

## Cooldown preservation before fresh acquisition

The previous actual store (`data/verifier-correction-1`) was inspected consistently, with its writer lock held in shared mode for the entire new bounded acquisition. Both previous runs were stopped, the raw/normalization boundary was 16/16, and the durable provider-cooldown table was empty. There was no block to transfer or bypass.

`tools/record_normalizer_v2.py` refuses an already existing new store/prefix, a nonempty old WAL requiring consistent inspection, an active old writer, or any active/manual/clock-uncertain old provider cooldown. If a prior provider is deferred, it aborts instead of using a new store to evade the block. `evidence/correction-2/cooldown-preflight.json` retains the exact decision and prior configuration hash. No alias, route, hostname or endpoint change was used.

## Actual acquisition, separate from tests

The recorder used its own curl transport, default certificate/hostname verification, one foreground cycle, one attempt per route and a 55-second acquisition ceiling. The run stopped cleanly after roughly four seconds, with raw/normalized boundary **8/8** and backlog zero.

| Actual capture | Receive time (IST, 26 October) | HTTP | Exact body bytes | Normalization |
| --- | --- | --- | --- | --- |
| GMX `/tokens`, sequence 3 | 01:48:19.069 | 200 | 13,122 | Nine required token identities accepted; no issue |
| GMX `/prices/tickers`, sequence 5 | 01:48:19.771 | 200 | 22,383 | Nine exact prices, markets 0..8; no issue |
| Hyperliquid xyz `/info`, sequence 7 | 01:48:20.480 | 200 | 60,927 | Twelve exact oracle prices, markets 9..20; explicit absent-provider-time evidence |

Each GMX price references the new sequence-3 metadata body/hash/chain. These were fresh network requests; the old responses were not copied into the new actual store. Identical token-metadata bytes naturally retain the same content hash. New ticker body SHA-256: `9277e5c4b2e5d177ab5dec0327d36bfe7f2e269f56cb03b2381c14f1bed13f8d`. New Hyperliquid body SHA-256: `94b4c8216aa5f658edb14371a360f1b092c9d5935f3c7aabe78a46e9f65588b9`.

The response shape is the only discrepancy requiring correction. The fresh bodies normalized under the accepted price/timestamp semantics; no canonical/SDK change or substitute rule was needed. Kraken was not used. Individual exact samples, transport metadata and normalization results are retained in `evidence/correction-2/actual-validation.json`, `normalized-prices.json`, the dedicated SQLite store and exported body blobs.

Cloudflare WARP is recorded as a **user-reported host-network change**, consistent with the origin's preceding successful retry. We did not enable, configure, independently attest or prove a causal diagnosis of WARP. `network_route=direct` means no application-level HTTP proxy; it does not assert the absence of a host tunnel. TLS verification was not bypassed. GMX/HL remain the same upstream origins used by the backend; separate production hosting, network/provider independence and equivalent independent corroboration remain unverified.

## Archive and anchor

The new archive is `evidence/correction-2/actual-prefix`, exact fixed prefix 1..8. Its separate local anchor is `evidence/correction-2/anchors/actual-prefix.sha256`:

```text
819ddac2aaf38448384886edf0578d09cffe5ac7dad934085b74f8f04ea84b04
```

Anchored raw/header/config/chain/result integrity and deterministic replay all match under normalizer v2. The anchor remains on this laptop, not independently controlled storage. Matching hashes demonstrate retained bytes and replay; they do not prove market coverage or approve an account.

## Regressions and preservation

**60 fixture checks pass:** the existing 52 checks, including all 19 cooldown regressions, plus eight focused v2 metadata tests. The new checks use the exact retained token/ticker body bytes with pinned hashes and clearly separated mutated variants. They cover the actual wrapper, legacy form, malformed/ambiguous wrappers and duplicate keys, duplicate/case-changed symbols, address mismatches, invalid decimals, unchanged exact price/time semantics, crash/restart normalization and versioned export/read-back. Offline reuse of retained actual bodies is classified as test evidence, not a fresh acquisition.

Before changing the parser, 128 current files were fingerprinted and a 35-file pre-parser source/config/documentation snapshot was frozen under `releases/pre-gmx-normalizer-v2`. **All 112 protected prior files are byte-for-byte unchanged**, including original/correction-1 reports, data/configuration, failed archives, anchors, fixture evidence and the origin's WARP-retry evidence. Existing frozen releases also match their 17-file and 28-file manifests.

All six earlier prefixes were verified using matching frozen normalizer-v1 source: the three original archives, the two correction-1 archives, and the origin's 1..16 WARP retry. The WARP prefix retains manifest hash `505c1b6fbed44c11749ee914c5043fc7c09b47fcf96404ba761baadeaf31fb48`, including the original eight SSL failures, the wrapper-rejection result, zero GMX prices and twelve HL prices under v1. None was relabeled as a v2 success. `evidence/correction-2/preservation-check.json` contains the file-level checks and all legacy read-backs.

Pre-parser source-manifest SHA-256: `3d0fe837e047d77edf263a0269d5625cd375d31ec86857c7e815ffa62a7cfa38`. Setup and matching-version replay commands are in `SETUP.md`; the concise updated handoff is `ORIGIN_HANDOFF.md` beside this report.

All changes are in `setl8-verif`. No backend/SDK/contracts, canonical pins, existing external services, verdicts, signing/submission, lifecycle actions, deployment, commits or pushes were introduced. Temporary recorders are stopped. Graphify is updated AST-only. Source independence and this small successful recording do not establish production readiness or continuous market coverage.
