# Milestone 1 correction: cooldown and actual acquisition

26 October 2026. The provider-cooldown correction is implemented and locally validated. **Full milestone acceptance remains pending successful actual GMX metadata/ticker and Hyperliquid xyz oracle acquisition.** The available direct network path still stalls at TLS for those destinations.

## Corrected behavior and checks

Cooldowns are durable and provider-wide across routes, hostnames, polling cycles and restarts. Delay-seconds and all three HTTP-date forms are parsed from exact retained header bytes. Very large values cannot become a short default. Malformed/unrepresentable/ambiguous supplied values require manual review without provider contact. Past dates/zero use a minimum floor; missing-header 429 has a conservative 60-second default. Response capture, completion and effective cooldown commit together before acknowledgement. Deferrals retain decision, raw-header references, provider scope and deferred routes. There is no unbounded cooldown sleep.

**52 fixture checks pass**: the 33 earlier foundation/transport checks and 19 controlled-clock cooldown regressions, including multi-cycle/restart, HTTP-date/numeric/huge/past/malformed values, clock changes, process death after committed response, route-hostname changes, alias rejection, atomic rollback, bounded stop/duration, and archive replay. Results and source fingerprints are in `evidence/correction-1/fixture-validation.json` and `.txt`.

The retained 18-record cooldown fixture uses numeric GMX and HTTP-date HL throttles, three initial cycles and a two-cycle restart. Exactly two simulated acquisitions occur; all later provider attempts defer. It performs no network request. The fixture prefix verifies and replays exactly.

## Connectivity findings and actual evidence

Actual executable: `/usr/bin/curl` 8.7.1, SecureTransport/LibreSSL 3.3.6. The route is explicitly direct; no proxy environment variables or system proxy entries were visible. DNS and TCP succeed for both target hosts. TLS stalls after ClientHello with no peer certificate/HTTP response. Increasing connect/total budgets from 3/8 to 15/20 seconds, forcing TLS 1.2, and using an independent Python/OpenSSL TLS implementation did not resolve it. A direct HTTPS control with the same curl completed verified TLS and HTTP 200.

The diagnosed boundary is destination-specific TLS establishment, not DNS/TCP, and not a demonstrated loss of inherited proxy settings. These observations do not locate the responsible policy/intermediary/remote edge. Required dependency: a functioning approved TLS egress path to `arbitrum-api.gmxinfra.io:443` and `api.hyperliquid.xyz:443`, with network-owner visibility or an explicitly supplied approved route. No usable proxy endpoint/authentication/authorization was available; no proxy, credentials, endpoint replacement or TLS bypass was introduced.

Only after diagnosis, one corrected recorder run used the unchanged launch endpoints, its own transport/normalizer and extended budgets. It stopped after ~45 seconds (one bounded cycle): **eight evidence records, three SSL connection failures, zero successful HTTP responses, zero normalized prices, zero backlog**. Individual metadata and read-back are in `evidence/correction-1/actual-validation.json`. No actual payload reached parsing; no canonical price-semantic change was justified or made. Kraken was not used to substitute for launch feeds.

## Archive anchors

All SHA-256 anchors are retained separately from their corresponding archive directory, on this laptop. They are not independently controlled external attestations.

| Archive | Prefix | Manifest SHA-256 |
| --- | --- | --- |
| New corrected actual attempt | 1..8 | `0a022f4faeb0453e344bdd5e485d9d15f02d1c875c6febb4a8d19926f13a4535` |
| New controlled-clock cooldown fixture | 1..18 | `19bd4306338bba3156444e754e19dd6c1f1b7c9fac349785ccf782d5cd979a53` |
| Preserved original actual attempt 1 | 1..27 | `a035d65dfea582edb8c2be1e876510e54f1fe01a0f88fb3d57daa3e12e6d4299` |
| Preserved original actual final | 1..42 | `cd9a7dc3a1ce2d8ea7b8bcdf1de4011344d02504ad3d63af820ab6c2f3e8a2ca` |
| Preserved original synthetic fixture | 1..16 | `608ae7aff48581db0a8e6661581a0d5f7bc03a7cc7b9782d4e37f6bd854c3a0b` |

Both new prefixes pass anchored integrity and deterministic read-back. All three original prefixes were also verified using their frozen matching original source.

## Preservation and boundaries

Before editing, 53 original files were fingerprinted, including source and protected evidence/documents/configuration/data. The 17-file matching source snapshot is retained under `releases/milestone-1-original`. **All 41 protected original files are byte-for-byte unchanged**, with no preservation mismatches. Existing implementation files changed only where needed for the correction; their original copies remain hash-matched in the frozen snapshot.

Preservation baseline SHA-256: `7a15be762063abc79654373cf77e0410eb2f57b05348bfc33979813c25ab68ef`. Frozen-source manifest SHA-256: `d8241fb032bf3eff117a65c677f22338e52e1a2af12729444c7365a1e344d9c0`. `evidence/correction-1/preservation-check.json` records file-by-file checks and original-version read-backs.

Current setup and compatibility instructions are in `SETUP.md`; detailed behavior is in `COOLDOWN_CONTRACT.md`; raw diagnostic findings/dependency are in `CONNECTIVITY.md`. The original reports were deliberately not amended in place. A concise updated handoff is `ORIGIN_HANDOFF.md` beside this report.

All work is confined to `setl8-verif`. No backend/SDK/contracts or their services were changed or started. There are no account verdicts, transaction signing/submission, lifecycle actions, deployments, commits or pushes. Temporary recorder and fixture processes are stopped. Graphify is refreshed AST-only after source changes. Equivalent independent corroboration and separate production hosting/network/provider independence remain unverified; even successful same-upstream acquisition would not resolve them.
