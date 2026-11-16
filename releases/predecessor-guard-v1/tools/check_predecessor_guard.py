"""Focused offline gate and retained synthetic burst evidence; no real acquisition."""
import ast
import io
import json
from pathlib import Path
import shutil
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_predecessor_guard import GuardFixtures
from verifier.archive import export_prefix, verify_prefix
from verifier.predecessors import GuardBlocked
from verifier.store import Store
from verifier.util import canonical, digest, write_new

OUT = ROOT / "evidence/predecessor-guard-1"


def main():
    if (OUT / "validation.json").exists():
        raise ValueError("retain prior checks; use a separately named evidence run")
    modules = set()
    for path in (ROOT / "verifier").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.Import): modules.update(a.name.split(".")[0] for a in node.names)
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module: modules.add(node.module.split(".")[0])
    if modules - sys.stdlib_module_names:
        raise ValueError("non-standard runtime dependency")
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GuardFixtures))
    write_new(OUT / "tests.txt", output.getvalue().encode())
    if not result.wasSuccessful():
        print(output.getvalue()); raise SystemExit(1)
    fixtures = GuardFixtures(); fixtures.setUp()
    readbacks = []
    try:
        opened = fixtures.burst()
        fixtures.clock.step(5)
        closed = fixtures.burst("close")
        if (opened["state"], closed["state"], len(fixtures.calls)) != ("new_btc_recorded", "new_btc_recorded", 4):
            raise ValueError("offline two-burst fixture failed")
        (OUT / "anchors").mkdir()
        for phase in ("open", "close"):
            source = fixtures.root / (phase + "-evidence")
            shutil.copytree(source / "prefix", OUT / ("fixture-"+phase+"-prefix"))
            shutil.copyfile(source / "anchors/prefix.sha256", OUT / "anchors" / ("fixture-"+phase+".sha256"))
            for name in ("result.json", "observations.json", "btc-evidence.json", "preflight.json"):
                shutil.copyfile(source / name, OUT / ("fixture-"+phase+"-"+name))
            anchor = (OUT / "anchors" / ("fixture-"+phase+".sha256")).read_text().strip()
            readbacks.append(verify_prefix(OUT / ("fixture-"+phase+"-prefix"), anchor))
    finally:
        fixtures.tearDown()
    blocked = GuardFixtures(); blocked.setUp()
    try:
        blocked.response(header=b"3600")
        try:
            blocked.burst()
            raise ValueError("active predecessor cooldown was bypassed")
        except GuardBlocked as error:
            block = {"reason": str(error), "fixture_acquire_calls": len(blocked.calls),
                     "owned_store_created": blocked.owned.exists()}
        store = Store(blocked.prior_cfg,readonly=True)
        try:
            exported = export_prefix(store, OUT / "fixture-blocked-prefix", OUT / "anchors/fixture-blocked.sha256")
        finally:
            store.close()
        readbacks.append(verify_prefix(OUT / "fixture-blocked-prefix", exported["manifest_sha256"]))
    finally:
        blocked.tearDown()
    saved = json.loads((OUT / "accepted-preservation-baseline.json").read_text())
    mismatch = [p for p,h in (saved["accepted_sources"] | saved["protected_prior"]).items() if digest((ROOT/p).read_bytes()) != h]
    if mismatch: raise ValueError("accepted artifact changed: "+str(mismatch))
    paths = ("config/devnet-btc-on-demand-v1.json", "data/devnet-btc-on-demand-v1", "data/btc-go-control-v1")
    if any((ROOT/p).exists() for p in paths): raise ValueError("operational launch paths unexpectedly exist")
    report = {"format":"setl8-predecessor-guard-validation-v1", "evidence_class":"fixture",
              "tests_run":result.testsRun,"errors":len(result.errors),"failures":len(result.failures),
              "existing_74_test_campaign":"retained; not repeated", "actual_provider_or_RPC_calls":0,
              "successful_offline_burst_acquire_calls":4,"blocked_predecessor":block,
              "fixture_readbacks":readbacks,"stdlib_only_runtime":True,
              "accepted_source_files_checked":len(saved["accepted_sources"]),
              "protected_prior_files_checked":len(saved["protected_prior"]),"preservation_mismatches":mismatch,
              "operational_paths_exist":{p:(ROOT/p).exists() for p in paths},
              "new_source_sha256":{str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in (
                  ROOT/"verifier/predecessors.py",ROOT/"verifier/btc_burst.py",ROOT/"tools/btc_go.py",
                  ROOT/"tools/check_predecessor_guard.py",ROOT/"tests/test_predecessor_guard.py")}}
    write_new(OUT / "validation.json",canonical(report)+b"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()
