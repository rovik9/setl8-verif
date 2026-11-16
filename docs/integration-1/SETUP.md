# Integration consumer run steps

Run from `/Users/rovik/Documents/setl8-verif` with Python 3.12 or newer. There are no external runtime dependencies, public listener, proxy credentials or network requests in this interface. The input is the already accepted actual acquisition archive and its separately retained anchor.

```sh
cd /Users/rovik/Documents/setl8-verif
PYTHONDONTWRITEBYTECODE=1 python3 -m verifier observations \
  /Users/rovik/Documents/setl8-verif/evidence/correction-2/actual-prefix \
  --anchor /Users/rovik/Documents/setl8-verif/evidence/correction-2/anchors/actual-prefix.sha256 \
  --limit 3 --max-age-ms 60000
```

This returns a compact JSON document on stdout. With the current wall clock the retained prices are stale. The interface never makes another request to refresh them. A supplied `--config` is unnecessary for `observations`; it derives identities and policy inputs from the verified archive and the pinned catalog. It never opens the active recording store.

For the next page, run the same command with `--cursor 'VALUE_FROM_page.next_cursor'`. Leave out `--max-age-ms` to use the value bound into the token, or repeat 60000 exactly. Leave out `--as-of-ns` so the cursor reuses the first page's evaluation time. Stop at `page.has_more = false` and a null cursor. Always check the exit code, `format`, evidence class and manifest hash. Read `health` for aggregate coverage and the event page for all retained observations, metadata, gaps and errors through that cutoff.

For a deterministic replay of the retained integration demonstration, add `--as-of-ns 1793472023679128000`. Its three capture pages and all 21 exact prices are retained in `evidence/integration-1/actual-page-1.json`, `actual-page-2.json` and `actual-page-3.json`. These are views of the earlier acquisition, with `scope.new_public_acquisition = false`.

For the separate synthetic cooldown demonstration:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m verifier observations \
  /Users/rovik/Documents/setl8-verif/evidence/integration-1/fixture-prefix \
  --anchor /Users/rovik/Documents/setl8-verif/evidence/integration-1/anchors/fixture-prefix.sha256 \
  --limit 20 --as-of-ns 1792959501000000000
```

That prefix is labeled `fixture` and must never count as actual acquisition. It contains 21 synthetic prices, a GMX provider-wide 429 cooldown and synthetic session markers. Its independently retained anchor and deterministic read-back are under `evidence/integration-1/`. The fixture's explicit new store is `/Users/rovik/Documents/setl8-verif/data/integration-observation-fixture`. It is separate from every accepted store. Temporary observation/replay/test directories are also separate and contain no retained account state.

The complete contract is `docs/integration-1/INTERFACE.md`; the machine schema is `schemas/observations-v1.schema.json`. The API entry point is `verifier.observations.export_observations(directory, anchor, *, cursor=None, limit=5, as_of_ns=None, max_age_ms=None)`. `as_of_ns` is a canonical decimal string; `max_age_ms` and `limit` are bounded Python integers. The CLI is the stable process boundary for a consumer outside this repository.

Run future checks into a **new** evidence directory, for example:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tools/check.py \
  --output-dir /Users/rovik/Documents/setl8-verif/evidence/integration-review-new
```

Always provide `--output-dir`: the historical default still names accepted correction-2 evidence. Do not overwrite the accepted reports to collect a later check. `tools/make_observation_evidence.py` and `tools/verify_integration_preservation.py` are one-shot retained evidence builders; they refuse existing outputs. Their completed results are under `evidence/integration-1/`.

All seven earlier prefixes remain readable with their matching retained releases, as recorded in `evidence/integration-1/preservation-check.json`. Normalizer-v1 requires its old source; current observation export deliberately refuses a different normalizer identity. This interface requires no store migration, normalization rewrite, acquisition campaign or change in network configuration.
