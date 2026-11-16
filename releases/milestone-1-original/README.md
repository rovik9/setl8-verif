# Setl8 verifier: milestone 1

A runnable foreground service that records public market data into its **own SQLite database**, retains exact response entity bytes, normalizes independently, recovers durable progress, and exports verifiable fixed evidence prefixes. This milestone has no account replay, approval, signing, submission, lifecycle, custody or payout capability.

## Run locally

Requires Python 3.12 or newer, SQLite with WAL, and curl with HTTPS support. The checked environment is recorded in `evidence/fixture-validation.json`; there are **no third-party Python dependencies**. Linux and macOS are intended targets; this milestone was checked on macOS. Windows is not supported by the Unix process-lock/pipe implementation.

```sh
cd /Users/rovik/Documents/setl8-verif
python3 tools/check.py
python3 -m verifier record --duration 30 --cycles 1
python3 -m verifier health --limit 100
python3 -m verifier inspect --after 0 --limit 10
```

The default data directory is `/Users/rovik/Documents/setl8-verif/data/verifier-local`; the only database filename is `verifier.sqlite3`. No database URL or backend credentials are accepted. The service opens no listening port. `record` is foreground-only, requires a duration (maximum 86,400 seconds), and exits after that bound or optional cycle count. A cycle polls the configured provider routes sequentially. Requests already in flight may finish up to their bounded request deadline after the recording duration; shutdown normalization also takes bounded per-record transactions. This is periodic snapshot recording, with unknown updates between polls.

Send Ctrl-C or SIGTERM to the recorder process for a controlled stop. SIGKILL, power loss, or unavailable storage can leave the last durable run state uncertain. No daemon, scheduler, recurring job, backend worker or frontend process is started.

For another installation, copy `config/local.json`, set an **absolute, dedicated** `data_dir`, and choose explicit `host_failure_domain`, `network_provider`, provider list and recording bounds. Then supply `--config /absolute/path/to/config.json` **before** the command. Unknown fields, symlinks, backend-repository paths and changed configuration for an existing store are refused. Configuration is immutable per data directory. Start a new directory to change it; never edit the recorded settings to bypass the check.

## Recovery, export and read-back

```sh
python3 -m verifier normalize
python3 -m verifier export evidence/my-prefix --anchor evidence/anchors/my-prefix.sha256
python3 -m verifier verify evidence/my-prefix --anchor evidence/anchors/my-prefix.sha256
```

`normalize` obtains the exclusive writer lock, marks interrupted requests as uncertain, and drains retained raw evidence. Starting a new bounded recording also recovers automatically. Do not run normalization beside an active recorder. `health`, `inspect` and `export` open the database read-only. Inspection is keyset-paginated, with limits 1..100.

Export requires the selected prefix to be normalized. If the recorder is active, use `--through N` for a known normalized boundary. The default selects the raw tip and rejects pending normalization. Exports and anchor files must be new paths. Keep the SHA-256 anchor separately from the export, preferably on separately controlled storage; the included example anchor is on this laptop and is not an external authenticity attestation. Verification checks the anchor, raw bytes, headers, configuration, ordered hash chain, sequence completeness, all normalization results, and a deterministic replay into a disposable local SQLite database. It does not consult the source database or network.

Retain the matching source release: the normalizer identity includes the SHA-256 of `verifier/normalize.py`, with the v1 storage/semantic annotation contract documented in `docs/CONTRACTS.md`. The fixture report fingerprints every implementation/test/tool source file. Changing normalization semantics requires a new version and data directory. There is no silent in-place re-normalization of old results. The verifier rejects an unavailable normalizer version.

## What the checked evidence says

Fixture validation, actual network-attempt evidence, and operational observations are separate. See `docs/MILESTONE_1.md` and `evidence/fixture-validation.json` for results. The actual-provider attempts on this laptop timed out during SSL connection establishment and yielded **zero normalized prices**. Their exact failure evidence remains preserved and exported. Successful provider decoding is proven by isolated fixtures, not a successful live-provider capture in this environment.

The GMX and Hyperliquid clients are independent software/acquisition implementations, but share the configured upstream origins with the backend. Kraken BTC/USD, ETH/USD and SOL/USD last spot trades are contextual observations with different price meaning. **Equivalent, independent market corroboration is unavailable for all 21 launch markets in this milestone.** Separate production host, network/provider and underlying-origin independence remain unverified. Health and matching hashes cannot approve an account or enable trading.

Read `docs/PROVIDERS.md`, `docs/CONTRACTS.md`, `docs/FUTURE_INTERFACES.md`, and `docs/ORIGIN_HANDOFF.md` for the provider mapping, evidence contract and integration boundaries.
