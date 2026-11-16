"""Explicit GO-only runner. No defaults start acquisition; no keys or chain calls."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from verifier.btc_burst import production_run
from verifier.util import safe_path, strict_json


def main():
    p = argparse.ArgumentParser(description="One phase-specific reviewed BTC acquisition burst; no backend admission")
    p.add_argument("phase", choices=("open", "close"))
    p.add_argument("--config", required=True)
    p.add_argument("--go", required=True, help="Fresh explicit human/Origin acquisition GO JSON; not a signing grant")
    p.add_argument("--context", required=True, help="Exact caller-reviewed actual market/account/bridge context JSON")
    a = p.parse_args()
    def read(path):
        path = safe_path(path)
        if not path.is_file() or path.stat().st_size > 8192:
            raise ValueError("missing/oversize GO/context")
        return strict_json(path.read_bytes())
    return production_run(a.config, a.phase, read(a.go), read(a.context))


if __name__ == "__main__":
    try:
        result = main()
        print(json.dumps(result, separators=(",", ":")))
        sys.exit(0 if result["state"] == "new_btc_recorded" else 2)
    except Exception as e:
        print(json.dumps({"error": type(e).__name__, "detail": str(e)[:300], "acquisition_not_implied": True}), file=sys.stderr)
        sys.exit(1)
