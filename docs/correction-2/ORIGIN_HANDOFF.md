# Origin handoff: GMX normalizer v2 and successful acquisition

The retained GMX `/tokens` wrapper mismatch is corrected under explicit normalizer identity `setl8-verifier-normalizer-v2:4b4ff3f8500176ecf4592bfdec97e75e64f8c6bfddc0a456ec52a10c22023b1f`. It accepts the observed `{"tokens":[...]}` and the legacy array form, preserving exact symbol/address/integer-decimals checks and unchanged GMX price/rounding/millisecond semantics. Unknown/ambiguous wrappers and identities fail with evidence. Old outcomes were not rewritten.

**Fresh actual acquisition succeeded:** GMX metadata and tickers plus Hyperliquid xyz all returned HTTP 200 with normal TLS validation. New metadata supports **nine GMX prices (markets 0..8)**, and HL produced **twelve oracle prices (9..20)**. All 21 launch markets are represented. GMX prices reference the new metadata capture; HL provider time remains absent and explicit. The bounded recorder stopped cleanly at raw/normalized **8/8**, backlog zero.

New fixed prefix: `/Users/rovik/Documents/setl8-verif/evidence/correction-2/actual-prefix`. Separate anchor: adjacent `anchors/actual-prefix.sha256`. Manifest SHA-256: `819ddac2aaf38448384886edf0578d09cffe5ac7dad934085b74f8f04ea84b04`. Anchored integrity and deterministic v2 read-back match.

Before creating the new versioned store, the old actual store was checked consistently: no active provider cooldown, both runs stopped, boundary 16/16. A shared old-store writer lock was held throughout the new acquisition. Cooldown logic is unchanged; no new-store/route/host/alias evasion occurred. **60 checks pass**, including all 52 earlier checks and eight v2 metadata regressions using retained real response bytes plus malformed/ambiguous variants.

All **112 protected prior files** are byte-identical; the 35-file pre-parser source snapshot and existing 17/28-file releases verify. All six prior prefixes read back with matching v1 source, including the WARP retry hash `505c1b6fbed44c11749ee914c5043fc7c09b47fcf96404ba761baadeaf31fb48`. Earlier SSL failures and v1 wrapper rejection remain recorded as originally normalized.

WARP is a user-reported host-network change, not proven causal routing, separate hosting or independent provider evidence. GMX/HL still share the backend's upstream origins. Equivalent independent corroboration and separate production hosting remain unverified. No canonical/SDK repin, other-repository changes, verdict, signing/submission, lifecycle action, deployment, commit or push occurred. Recorders are stopped.

Full report: `/Users/rovik/Documents/setl8-verif/docs/correction-2/REPORT.md`. Current setup: adjacent `SETUP.md`. Machine evidence, exact samples, cooldown preflight, source hashes and preservation checks: `/Users/rovik/Documents/setl8-verif/evidence/correction-2/`. These results are ready for origin inspection; they do not constitute an account approval or production-readiness claim.
