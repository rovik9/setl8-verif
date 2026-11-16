# Actual acquisition diagnosis

26 October 2026, Asia/Kolkata. Diagnostics were completed before the corrected recorder was run. Results remain separate from fixtures and original milestone artifacts under `evidence/correction-1`.

## Executable, route and timeout findings

The executable selected by the original service was `/usr/bin/curl`, build 8.7.1, libcurl 8.7.1, SecureTransport/LibreSSL 3.3.6, with AsynchDNS, TLS and IPv6 support. No other installed curl candidate was found at the inspected standard/Homebrew paths. The corrected configuration pins this explicit executable path and records it with `network_route=direct` in each response envelope.

Both versions disable curl configuration-file loading, use `--noproxy '*'`, strip inherited proxy/CA/credential environment variables, preserve default CA/hostname verification, and disable redirects. The inspected process had **no proxy environment variables** and `scutil --proxy` exposed no system proxy entries. There was no visible proxy configuration for the old policy to discard. We did not invent a proxy, inherit credentials or change the target endpoints.

The [curl option reference](https://curl.se/docs/manpage.html#--connect-timeout) explains that the connection-time budget includes DNS, TCP and TLS handshakes. The original 3-second connection budget, rather than its 8-second overall budget, was the timeout reached. This was investigated rather than assumed to be the root cause.

| Probe | DNS / TCP evidence | TLS / HTTP outcome |
| --- | --- | --- |
| GMX original curl budgets | DNS ~0.002 s; TCP ~0.053 s to an advertised IPv4 address | ClientHello sent; no completed handshake/peer certificate; SSL connection timeout at ~3 s |
| GMX larger budgets | DNS ~0.003 s; TCP ~0.063 s | Same failure at ~15 s, with 20-second total budget |
| Hyperliquid larger budgets | DNS ~0.066 s; TCP ~0.117 s | Same failure at ~15 s |
| GMX forced TLS 1.2 | DNS ~0.003 s; TCP ~0.068 s | Same failure at ~15 s; no TLS verification bypass |
| Independent Python/OpenSSL 3.6.4 | GMX and HL resolved; TCP connected to two advertised IPv4 addresses each in ~0.04–0.06 s | Default-trust, exact-hostname TLS handshakes timed out at 5 s on all four connections |
| HTTPS control, `www.rfc-editor.org` | DNS ~0.145 s; TCP ~0.195 s | Same curl/direct route completed verified TLS at ~0.305 s and HTTP 200 at ~1.81 s |

The control host is only a connectivity control, never a market-price source. No provider address override, alternate market endpoint, fallback host, unsigned TLS mode, custom trust bypass or transaction endpoint was used.

The concrete failure boundary is **after TCP establishment, during the TLS handshake to both market-provider destinations**. Increasing the time budget and using an independent TLS implementation did not resolve it. The successful control shows direct HTTPS is usable for at least one destination; `--noproxy '*'` alone is not demonstrated to be the cause. These client observations cannot identify whether local/egress policy, an intermediary, the route, or the provider/CDN edge caused the destination-specific stalls. They are not evidence of an API throttle, a rejected certificate, or a returned provider payload.

## Remaining dependency

Successful acquisition requires a functioning, approved TLS egress path to `arbitrum-api.gmxinfra.io:443` and `api.hyperliquid.xyz:443`. Network-owner/egress-policy visibility or an independently supplied approved route is needed to distinguish and remedy the remaining cause. No usable proxy endpoint, authentication mechanism or associated authorization was present in the available configuration.

No proxy support was added speculatively. If an explicit proxy is later necessary, its endpoint, allowed destinations and trust policy need review. Credentials must enter through a separately protected runtime mechanism and stay outside config identity, command-line/log output and exported evidence. A proxy would add an intermediary and failure domain; shared proxies weaken acquisition independence. Origin certificate/hostname verification must remain enabled, and an intercepting CA must not be silently trusted. Separate host, network/provider and ultimate market-origin independence remain unverified.

## Corrected actual recorder result

After diagnosis, one foreground run used the verifier's own transport and normalizer, v2 configuration, explicit direct route, 15-second connect/20-second total budgets, one attempt per route, at most one cycle and a 55-second acquisition ceiling. It ran **01:07:14–01:07:59 IST** and stopped with a durable receipt.

GMX `/tokens`, GMX `/prices/tickers`, and Hyperliquid xyz `metaAndAssetCtxs` each timed out during SSL connection establishment after ~15 seconds. The new store contains eight raw/normalized evidence records, **three failed responses, zero successful responses and zero normalized prices**, with backlog zero. Exact empty response-body bytes/hashes, endpoint, request/timing identity, executable, route and failure diagnostics are preserved. No response reached HTTP, so there is no new actual payload to compare against the accepted price specification and no actual cooldown header to claim as observed.

The eight-record fixed prefix was exported, separately anchored and verified with deterministic read-back. This verifies failure evidence and replay, not successful acquisition. **The acceptance gate for successful GMX metadata/tickers and Hyperliquid xyz oracle prices remains open.** Kraken was omitted from this run and cannot satisfy either launch-price gate.

## Retained diagnostic files

- `network-inventory.json`: actual curl builds and secret-safe proxy inventory.
- `network-stages.json`: bounded DNS/TCP/TLS workers using OpenSSL with normal validation.
- `curl-default-diagnostic.json`: original budgets, verbose TLS stage and curl timing counters.
- `gmx-extended-direct.json`, `hyperliquid-extended-direct.json`, `gmx-tls12-direct.json`: unchanged target endpoints with bounded diagnostic variations.
- `control-rfc-direct.json`: successful direct HTTPS control with verification enabled.
- `actual-validation.json`: the corrected recorder's individual acquisition metadata, stopped run, sample count, health and archive read-back.

The JSON records retain public endpoint/IP/timing diagnostics. No proxy credentials or private keys were collected or recorded.
