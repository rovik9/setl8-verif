# Normalizer-v2 setup and matching-version verification

This addendum supersedes the active-parser/acquisition instructions in the preserved historical reports. Original documents and evidence remain unchanged.

The current CLI defaults to `config/correction-2.json`, operational format v2, explicit `setl8-verifier-normalizer-v2`, and data directory `/Users/rovik/Documents/setl8-verif/data/verifier-normalizer-v2`. Its network-provider label records user-reported Cloudflare WARP without asserting independence. Provider cooldown behavior is unchanged. V2 parser results are never written into older stores.

```sh
cd /Users/rovik/Documents/setl8-verif
python3 tools/check.py
python3 tools/verify_preservation_2.py
python3 -m verifier health
python3 -m verifier inspect --after 0 --limit 20
python3 -m verifier verify evidence/correction-2/actual-prefix \
  --anchor evidence/correction-2/anchors/actual-prefix.sha256
```

The check tool writes new results to `evidence/correction-2`, not the earlier validation files. The retained actual run was made with `tools/record_normalizer_v2.py`. That helper performs a cooldown preflight against the old actual store, holds its writer lock shared throughout the new acquisition, and refuses to overwrite/repeat the existing store or prefix. It is an auditable one-run handoff tool, not a scheduler.

Do not restart an old recorder or select another directory/alias/hostname to evade a cooldown. A later bounded recording with the active configuration uses the existing v2 store and its provider gate:

```sh
python3 -m verifier record --duration 55 --cycles 1
```

Every invocation is foreground and bounded. No recorder was left running after this task.

Older archives deliberately retain their v1 outcomes and identities. Verify them with the frozen matching pre-parser source; do not ask the current parser to reproduce a v1 result under a v2 identity:

```sh
cd /Users/rovik/Documents/setl8-verif/releases/pre-gmx-normalizer-v2
python3 -m verifier verify \
  /Users/rovik/Documents/setl8-verif/evidence/warp-retry-20261025T200211Z-875000/prefix \
  --anchor /Users/rovik/Documents/setl8-verif/evidence/warp-retry-20261025T200211Z-875000/anchors/prefix.sha256
```

`tools/verify_preservation_2.py` automates all six prior-prefix read-backs and checks their files and old source releases. It writes only correction-2 results. The older preservation/check/fixture tools belong to their historical milestones; running them with their historical output paths could overwrite retained validation files, so use the current commands above.

The standalone prefix export remains evidence replay, not full database restore. Keep the anchor separate from its archive and retain the matching source release. Neither successful acquisition nor replay supplies account-verdict/signing/lifecycle authority.
