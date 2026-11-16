# Origin handoff: predecessor guard and bounded BTC runner

Implemented only the missing predecessor-cooldown guard, a phase-GO bounded recorder/export wrapper and scoped offline fixtures. No accepted file was modified. **27 new focused tests pass, zero failures/errors.** The previous 74-test evidence was reused, not rerun. No provider/RPC call, operational store/config/control launch, authority/key use, chain action, signing, purchase-grant renewal, deployment, commit or push occurred.

New code: `verifier/predecessors.py`, `verifier/btc_burst.py`, `tools/btc_go.py`. Full command/GO/context/output/locking contract: `docs/predecessor-guard-1/CONTRACT.md`. New tests and evidence helper: `tests/test_predecessor_guard.py`, `tools/check_predecessor_guard.py`.

The guard inventories all store/sidecar locations under the owned data tree, including the declared future owned store, and refuses unregistered/partial/unknown state. It pins all three prior actual stores from accepted anchored manifests. Fixed-order shared locks/global runner lock are nonblocking; nonempty WAL/journal, raw/hash/chain/config/cutoff errors, unfinished runs/requests, backlog and regressed clocks refuse. It reuses the unchanged cooldown parser against every exact raw response, reconstructs strongest provider decisions and compares the complete projection, detecting missing/deleted/forged rows. Manual/active/unknown states make no request. The exact pinned legacy prefix is not treated as an arbitrary empty table.

The wrapper reuses accepted `service.run`/transport/normalizer/export/observations. It allows one Open attempt and one Close attempt, each at most two GMX route calls. Each phase needs a fresh explicit GO file (max five-minute lifetime), exact reviewed market/account/bridge context hash and exact operational config identity. Failures consume their phase slot. Close requires the same context and exact successful Open cutoff/chain. Re-enumeration/clock checks run before every callback. The future owned store's existing durable gate remains authoritative across its routes/restarts; shared owned locking and empty-WAL/cutoff checks fence export after the service stops. No retry campaign or fallback route/provider/store is added.

Candidate evidence requires a new successful metadata+ticker pair and exact BTC identity/provenance, current-run complete-body evidence and exact source/receipt ages <=15 seconds after export. Stale/future/duplicate/conflict/partial/throttled or missing evidence cannot become a ready candidate. Source-2 canonical digest is zero. Original verifier receipt remains in the sample; backend receipt is null pending actual backend capture, and no canonical input is appended. Backend must recheck freshness, its actual receipt, immutable account mapping and canonical clock order.

The proposed configuration identity is `55a77e94cf1219544b12a70c588aa4d847421e146fe59058496d2163f3841030`. It is the exact earlier proposed config, not a created file or acquisition grant. Future commands, only after review and actual GO:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tools/btc_go.py open \
  --config /Users/rovik/Documents/setl8-verif/config/devnet-btc-on-demand-v1.json \
  --go /PATH/TO/REVIEWED/OPEN_GO.json --context /PATH/TO/REVIEWED/BTC_CONTEXT.json
```

Close uses phase `close` with its own GO and the same context. Production config/store/control paths are still absent. GO/context files are caller review references, not cryptographic deployed-state proof or authority-signing grants. The genuine backend admission/clock bridge and checked current deployed BTC Market/RuleSet/account context remain required. The static public P30 descriptor still does not supply all deployed market parameters; no mapping/pin was rewritten.

New evidence is under `evidence/predecessor-guard-1/`:

- `validation.json`, `tests.txt`: 27 offline regressions and stdlib dependency inventory.
- `fixture-open-prefix` + separate anchor: six records, two stub calls, nine fixture GMX samples.
- `fixture-close-prefix` + separate anchor: twelve-record extended prefix, four total stub calls.
- `fixture-blocked-prefix` + separate anchor: active cooldown; zero acquire calls and no owned-store creation.
- `final-audit.json`: all 31 accepted source/contract hashes and 272 protected prior hashes match; production paths absent; fixture scratch empty.
- `source-snapshot.json`: 35-file frozen current source/config/schema/contract bundle at `releases/predecessor-guard-v1/`; matching frozen source verified all three new fixture prefixes.

| Artifact | SHA-256 |
| --- | --- |
| New source manifest | `50cd34c60350b1b2ddc89cc2ba524c12b5ea136e2a84b960ac64d6ff30c15c5b` |
| Fixture Open archive/anchor | `87c468de29396dfd2a1045b405815de47f4da2bf7c8cb74ca04f615d919424e3` |
| Fixture Close archive/anchor | `501f27ca8d8ff382ec84555bae431ab57b16dc26f6349d061273206087d0b13f` |
| Fixture blocked archive/anchor | `f22dfeda4cfc32ddd53e15c6e8aa95a5a8ab1245ad6b53d1d8a2f22825ed2933` |

All three archives are explicitly `fixture`; none counts as fresh actual acquisition. Existing actual anchor `819ddac2...`, normalizer-v2 and observations-v1 remain unchanged. Graphify updated AST-only (877 nodes/1498 edges; no semantic API tokens).

Waiting for Origin review and actual acquisition GO. Genuine backend/current chain-context checks, authority/signing/publication/settlement approvals remain separate. Equivalent independent upstream corroboration and separate production hosting remain unverified.
