"""Read-only preservation/replay audit; all new results stay in integration-1."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence/integration-1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    baseline = json.loads((OUT / "preservation-baseline.json").read_text())
    allowed = {"verifier/__main__.py"}
    changed = [p for p, h in baseline.items() if not (ROOT / p).is_file() or sha(ROOT / p) != h]
    if set(changed) != allowed:
        raise ValueError("Unexpected baseline change: " + str(changed))
    snapshot = json.loads((OUT / "pre-interface-source-snapshot.json").read_text())
    frozen = ROOT / "releases/pre-observations-v1"
    if sha(frozen / "SOURCE_MANIFEST.json") != snapshot["manifest_sha256"]:
        raise ValueError("Pre-interface source manifest changed")
    for rel, expected in snapshot["files"].items():
        if sha(frozen / rel) != expected or baseline[rel] != expected:
            raise ValueError("Pre-interface source mismatch: " + rel)
    archives = [
        ("public-attempt-1", "anchors/public-attempt-1.sha256", "pre-gmx-normalizer-v2"),
        ("public-final", "anchors/public-final.sha256", "pre-gmx-normalizer-v2"),
        ("fixture-prefix", "anchors/fixture-prefix.sha256", "pre-gmx-normalizer-v2"),
        ("correction-1/public-attempt", "correction-1/anchors/public-attempt.sha256", "pre-gmx-normalizer-v2"),
        ("correction-1/cooldown-fixture", "correction-1/anchors/cooldown-fixture.sha256", "pre-gmx-normalizer-v2"),
        ("warp-retry-20261025T200211Z-875000/prefix", "warp-retry-20261025T200211Z-875000/anchors/prefix.sha256", "pre-gmx-normalizer-v2"),
        ("correction-2/actual-prefix", "correction-2/anchors/actual-prefix.sha256", "normalizer-v2")]
    scratch = ROOT / "data/integration-replay-scratch"
    scratch.mkdir(exist_ok=True)
    readbacks = []
    for archive, anchor, release in archives:
        source = ROOT / "releases" / release
        env = dict(os.environ, PYTHONPATH=str(source), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONNOUSERSITE="1", TMPDIR=str(scratch))
        result = subprocess.run([sys.executable, "-m", "verifier", "verify", str(ROOT/"evidence"/archive),
                                 "--anchor", str(ROOT/"evidence"/anchor)], cwd=source, env=env,
                                capture_output=True, text=True, timeout=15, check=True)
        readbacks.append({"archive": archive, "matching_source": release, "readback": json.loads(result.stdout)})
    mismatches = [p for p, h in baseline.items() if p not in allowed and sha(ROOT / p) != h]
    if mismatches:
        raise ValueError("Protected file changed during readback: " + str(mismatches))
    report = {"format": "setl8-verifier-integration-preservation-v1", "prior_files_fingerprinted": len(baseline),
              "protected_prior_files_checked": len(baseline)-len(allowed), "protected_mismatches": mismatches,
              "changed_prior_sources": changed, "matching_pre_interface_source_files": len(snapshot["files"]),
              "pre_interface_source_manifest_sha256": snapshot["manifest_sha256"],
              "protected_data_files": [p for p in baseline if p.startswith("data/")],
              "matching_source_archive_readbacks": readbacks}
    target = OUT / "preservation-check.json"
    if target.exists():
        raise ValueError("Existing integration preservation report is retained; choose a new report path")
    target.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k != "matching_source_archive_readbacks"}, indent=2))


if __name__ == "__main__":
    main()
