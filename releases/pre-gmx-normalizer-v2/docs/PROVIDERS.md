# Provider mapping and independence

Research date: 25 October 2026 (Asia/Kolkata). Source references were inspected read-only; exact fingerprints are in `reference-baseline.json`. The launch identity projection in `config/markets.json` is derived only from the accepted backend snapshot `vendor/lev/config/launch.json`, SHA-256 `a498c609e06a9980ef890f9e1cb1a0ad73c7974e8fe63f08bfe51e9cd15a3b1e`. It contains market/source/feed identities, with no substitute challenge rules. Its own bytes are pinned in configuration loading.

## Acquisition mapping

| Launch markets | Acquisition and identity | Exact price meaning | Time | Equivalent independent corroboration |
| --- | --- | --- | --- | --- |
| 0 BTC, 1 ETH, 2 SOL | GMX Arbitrum `GET /tokens`, then `GET /prices/tickers`; exact symbol and token address required | Unsigned min/max arithmetic midpoint in USD, scaled using token metadata decimals | `updatedAt` integer Unix milliseconds | Unavailable; additional Kraken spot observations have different meaning |
| 3 GOLD, 4 SILVER, 5 WTIOIL, 6 BRENTOIL, 7 SPY, 8 QQQ | Same GMX endpoints; exact configured symbol and token address | Same midpoint; these are the GMX configured instruments, without a substitute metal token, futures contract, CFD or valuation | Same provider time | Unavailable |
| 9 xyz:JP225, 10 xyz:KR200, 11 xyz:AAPL, 12 xyz:AMD, 13 xyz:AMZN, 14 xyz:GOOGL, 15 xyz:META, 16 xyz:MSFT, 17 xyz:NFLX, 18 xyz:NVDA, 19 xyz:PLTR, 20 xyz:TSLA | Hyperliquid `POST https://api.hyperliquid.xyz/info` with exactly `{"type":"metaAndAssetCtxs","dex":"xyz"}`; universe names must match the full configured `xyz:` name | Exact decimal-string `oraclePx` of that HIP-3 instrument; no mark, mid, last-trade, underlying cash-equity or index substitution | No provider timestamp; explicit local-receive basis | Unavailable |

GMX host is `https://arbitrum-api.gmxinfra.io`. The accepted fallback hosts are the same upstream service, so this milestone uses a single explicit host and bounded same-host retries. A different GMX hostname would not demonstrate origin independence. There is no automatic switch to an unrelated feed.

Context-only acquisition uses `GET https://api.kraken.com/0/public/Ticker?pair=XBTUSD,ETHUSD,SOLUSD`, exact response keys `XXBTZUSD`, `XETHZUSD`, `SOLUSD`, and decimal-string `c[0]` (last closed spot trade price). Quote currency is USD, not USDT/USDC. Provider time is absent from this response and remains null. The launch market association is retained for navigation, but instrument and price meaning explicitly identify Kraken spot; these observations cannot be admitted as the launch feed, treated as equivalent oracle values, or used to manufacture agreement.

## Official public-interface research

- [GMX Oracle Prices](https://docs.gmx.io/docs/api/rest-api/oracle-prices/) identifies the ticker/token routes and public operational surface. Its price-scaling formula and example `updatedAt` units differ from the accepted Setl8 probe/specification. We follow the unchanged accepted GMX specification and exact metadata, not the conflicting example. [GMX price integration guidance](https://docs.gmx.io/docs/api/gm-glv-prices/) also distinguishes oracle API displays, Reader input scaling and unrelated GM/GLV valuations.
- [Hyperliquid perpetuals info endpoint](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) documents `metaAndAssetCtxs`, the `dex` parameter, and the universe/context response. The published context example includes separate oracle/mark/mid fields and no provider time. This milestone uses bounded REST snapshots, not the backend WebSocket implementation; REST polling does not backfill WebSocket history.
- [Kraken ticker information](https://docs.kraken.com/api-reference/market-data/get-ticker-information) documents the public spot ticker interface, pair selection and last closed trade field. Its separate spot origin is useful context for crypto, but the result has a different meaning from a GMX min/max midpoint.

The inspected `setl8-lev-trading/handover/gmx-spec.md` and `oracle-sources.md` explain the accepted GMX units and source decisions. A read-only `git show` check confirmed both documents and `config/launch.json` are byte-identical to historical accepted revision `2c70883ac805f02844530cab5989a98f769ef73e`; hashes are in `accepted-config-reference-check.json`. No canonical code, rules, profile or SDK pin was imported from the advancing checkout. Their upstream research mentions licensed/authenticated alternatives; no such credentials, verified equivalent mappings or access grants were supplied here. We make no availability or price assertion for those commercial services and leave equivalent corroboration unavailable instead of guessing.

## Independence dimensions

| Dimension | Implemented evidence/boundary | Remaining limitation |
| --- | --- | --- |
| Software implementation | New Python acquisition, integer parser and SQLite storage, with no backend ingestion imports/copies and no SDK/runtime dependency | Source review and fixture checks are not a production audit |
| Acquisition process | Separate foreground verifier process; each request is an independently bounded public curl subprocess, with its own request ID and capture chain | No backend prices are used; local process separation does not establish host independence |
| Hosting/failure domain | Dedicated data directory and writer lock; configurable host-failure-domain label; suitable for a separate unprivileged deployment | This laptop is shared development infrastructure; production separation is unverified |
| Network/provider | Explicit provider endpoint and configurable network-provider declaration; default-trust TLS, direct network, no credential/proxy inheritance | The two clients can still share an ISP, DNS, CA, route or provider infrastructure. Labels are declarations, not attestations |
| Underlying market-data origin | GMX source is identified as unsigned GMX oracle data (accepted upstream research describes Chainlink behind it); HL source is the specific xyz oracle; Kraken is a spot venue | GMX and HL acquisition share backend origins; unsigned payloads do not authenticate all ultimate contributors. Kraken input independence does not prove an equivalent price or contributor disjointness |

Normalizing two copies of one upstream response cannot protect against that upstream being wrong. Every normalized sample marks equivalent independent corroboration unavailable. No agreement score, tolerance threshold, blend or trading admission policy is implemented.
