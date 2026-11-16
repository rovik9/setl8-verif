# Corrected service setup and preservation

The original README, milestone report, provider/contracts/interface documents, evidence, archives, anchors, original database and configuration files are preserved byte-for-byte. This document is the current setup addendum. Do not run the old `tools/check.py` from a frozen source directory against the original evidence paths.

The active CLI now defaults to `config/correction-1.json` (format v2), dedicated database directory `data/verifier-correction-1`, explicit `/usr/bin/curl`, direct-route policy and durable provider cooldown policy. No old configuration identity, normalization result or database was migrated or rewritten. V1 recording config is rejected by the corrected loader. Original recording code is retained for archive verification only, not for further acquisition.

```sh
cd /Users/rovik/Documents/setl8-verif
python3 tools/check.py
python3 tools/verify_preservation.py
python3 -m verifier health
python3 -m verifier inspect --after 0 --limit 20
python3 -m verifier verify evidence/correction-1/public-attempt \
  --anchor evidence/correction-1/anchors/public-attempt.sha256
python3 -m verifier verify evidence/correction-1/cooldown-fixture \
  --anchor evidence/correction-1/anchors/cooldown-fixture.sha256
```

The check tool writes new results to `evidence/correction-1/fixture-validation.json` and `.txt`; the original `evidence/fixture-validation.*` is untouched. An optional `--output-dir` must remain under the workspace and cannot be the original evidence directory. The retained synthetic cooldown fixture was generated with `tools/make_cooldown_evidence.py`; that tool refuses to overwrite it and makes no network requests.

Further acquisition is blocked by the diagnosed TLS dependency. When an approved working route is available, use the same corrected config/store so existing provider cooldowns remain effective. A bounded explicit run is:

```sh
python3 -m verifier record --duration 55 --cycles 1
```

This is a foreground command, not scheduled or unattended. No additional run should be interpreted as successful until retained GMX token metadata/ticker prices and Hyperliquid xyz oracle contexts actually normalize. No silent fallback or TLS bypass is supported. Do not replace a cooldown-bearing store to evade a hold.

The original matching source lives in `releases/milestone-1-original`. Its 17 files were copied and fingerprinted before edits. `tools/verify_preservation.py` verifies that frozen source and all 41 protected original files, then invokes that exact source to read all three original archives using their original separate anchors. For example:

```sh
cd /Users/rovik/Documents/setl8-verif/releases/milestone-1-original
python3 -m verifier verify /Users/rovik/Documents/setl8-verif/evidence/public-final \
  --anchor /Users/rovik/Documents/setl8-verif/evidence/anchors/public-final.sha256
```

Original normalization semantics and the price-parser source/hash remain unchanged. The new operational policy/version/configuration is retained in new captures and deterministic replay. Graph maintenance excludes `releases/`, `data/` and `evidence/` and uses only `graphify update .` (AST-only).
