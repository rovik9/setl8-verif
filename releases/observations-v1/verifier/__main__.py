import argparse
import json
from pathlib import Path
import sys
from .archive import export_prefix, verify_prefix
from .config import load, ROOT
from .service import run, recover, health
from .store import Store
from .util import safe_path, strict_json


def main():
    parser = argparse.ArgumentParser(description="Independent evidence recorder; no account verdict or transaction authority")
    parser.add_argument("--config", default=str(ROOT / "config/correction-2.json"))
    sub = parser.add_subparsers(dest="command", required=True)
    record = sub.add_parser("record")
    record.add_argument("--duration", type=float, required=True)
    record.add_argument("--cycles", type=int)
    sub.add_parser("normalize")
    status = sub.add_parser("health")
    status.add_argument("--limit", type=int, default=100)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("--after", type=int, default=0)
    inspect.add_argument("--limit", type=int, default=20)
    export = sub.add_parser("export")
    export.add_argument("destination")
    export.add_argument("--anchor", required=True)
    export.add_argument("--through", type=int)
    verify = sub.add_parser("verify")
    verify.add_argument("directory")
    verify.add_argument("--anchor", required=True)
    observations = sub.add_parser("observations", help="Read-only bounded observation/health page from a separately anchored archive")
    observations.add_argument("directory")
    observations.add_argument("--anchor", required=True)
    observations.add_argument("--cursor")
    observations.add_argument("--limit", type=int, default=5)
    observations.add_argument("--as-of-ns")
    observations.add_argument("--max-age-ms", type=int)
    args = parser.parse_args()
    if args.command == "observations":
        from .observations import export_observations
        return export_observations(args.directory, args.anchor, cursor=args.cursor, limit=args.limit,
                                   as_of_ns=args.as_of_ns, max_age_ms=args.max_age_ms)
    if args.command == "verify":
        from .archive import limited
        anchor = safe_path(args.anchor)
        directory = safe_path(args.directory)
        if directory in anchor.parents:
            raise ValueError("anchor must be retained separately from archive")
        return verify_prefix(directory, limited(anchor, 100).decode("ascii").strip())
    cfg = load(args.config)
    if args.command == "record":
        return run(cfg, args.duration, args.cycles)
    store = Store(cfg, readonly=args.command in ("health", "inspect", "export"))
    try:
        if args.command == "health":
            return health(store, args.limit)
        if args.command == "inspect":
            if args.after < 0 or not 1 <= args.limit <= 100:
                raise ValueError("inspection bounds: after>=0, limit=1..100")
            result = []
            for row in store.db.execute("SELECT seq,request_key,envelope,body_hash,chain_hash FROM captures WHERE seq>? ORDER BY seq LIMIT ?", (args.after,args.limit)):
                norm = store.db.execute("SELECT value FROM results WHERE seq=?", (row["seq"],)).fetchone()
                result.append({"seq": str(row["seq"]), "request_key": row["request_key"], "envelope": strict_json(row["envelope"]),
                               "body_sha256": row["body_hash"], "chain_sha256": row["chain_hash"], "normalization": strict_json(norm[0]) if norm else None})
            return {"captures": result, "next_after": result[-1]["seq"] if result else str(args.after)}
        if args.command == "normalize":
            with store.writer():
                recover(store)
                return {"normalized_through": str(store.cursor())}
        if args.command == "export":
            return export_prefix(store, args.destination, args.anchor, args.through)
    finally:
        store.close()


if __name__ == "__main__":
    try:
        output = main()
        print(json.dumps(output, separators=(",", ":")) if output.get("format") == "setl8-verifier-observations-v1" else json.dumps(output, indent=2))
    except (Exception, KeyboardInterrupt) as e:
        print(json.dumps({"error": type(e).__name__, "detail": str(e)[:400], "durable_stop_not_implied": True}), file=sys.stderr)
        sys.exit(1)
