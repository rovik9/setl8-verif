import base64
from pathlib import Path
import re
import tempfile
import uuid
from .config import identity
from .store import Store, chain_hash
from .util import canonical, digest, fsync_dir, safe_path, strict_json, write_new

FORMAT = "setl8-verifier-evidence-prefix-v1"


def export_prefix(store, destination, anchor, through=None):
    dest, anchor = safe_path(destination), safe_path(anchor)
    if dest.exists() or anchor.exists() or dest == anchor or dest in anchor.parents:
        raise ValueError("new archive and separate new anchor path required")
    through = store.tip() if through is None else through
    if not 1 <= through <= store.cursor():
        raise ValueError("export requires a fully normalized nonempty fixed prefix")
    dest.parent.mkdir(parents=True, exist_ok=True)
    anchor.parent.mkdir(parents=True, exist_ok=True)
    stage = dest.parent / ("." + dest.name + ".partial-" + uuid.uuid4().hex)
    stage.mkdir(mode=0o700)
    (stage / "blobs").mkdir()
    config_bytes = canonical(store.cfg)
    write_new(stage / "config.json", config_bytes)
    import hashlib
    aggregate = hashlib.sha256()
    blob_count = 0
    with (stage / "captures.jsonl").open("xb") as out:
        for seq in range(1, through + 1):
            row = store.get(seq)
            result = store.db.execute("SELECT value,value_hash FROM results WHERE seq=?", (seq,)).fetchone()
            if not result or digest(result[0]) != result[1]:
                raise ValueError("missing or corrupt normalization result")
            blob = stage / "blobs" / (row["body_hash"] + ".bin")
            if not blob.exists():
                write_new(blob, row["body"])
                blob_count += 1
            record = {"seq": str(seq), "request_key": row["request_key"], "envelope": strict_json(row["envelope"]),
                      "body_sha256": row["body_hash"], "headers_base64": base64.b64encode(row["headers"]).decode(),
                      "headers_sha256": row["headers_hash"], "chain_sha256": row["chain_hash"],
                      "normalization": strict_json(result[0]), "normalization_sha256": result[1]}
            line = canonical(record) + b"\n"
            out.write(line)
            aggregate.update(line)
        out.flush()
        import os
        os.fsync(out.fileno())
    manifest = {"format": FORMAT, "through": str(through), "config_sha256": identity(store.cfg),
                "config_file_sha256": digest(config_bytes), "captures_sha256": aggregate.hexdigest(),
                "chain_tip_sha256": store.get(through)["chain_hash"], "blob_count": str(blob_count),
                "normalizer_id": store.cfg["normalizer_id"], "evidence_class": store.cfg["evidence_class"],
                "claims": {"market_coverage": "unknown", "host_independence": "unverified", "account_verdict": "unavailable"}}
    encoded = canonical(manifest)
    write_new(stage / "manifest.json", encoded)
    fsync_dir(stage)
    stage.rename(dest)
    fsync_dir(dest.parent)
    manifest_hash = digest(encoded)
    write_new(anchor, (manifest_hash + "\n").encode())
    return {"archive": str(dest), "anchor": str(anchor), "manifest_sha256": manifest_hash, "through": str(through)}


def limited(path, maximum):
    path = safe_path(path)
    if not path.is_file() or path.stat().st_size > maximum:
        raise ValueError("missing or oversize archive file")
    with path.open("rb") as f:
        return f.read(maximum + 1)


def verify_prefix(directory, expected_hash):
    directory = safe_path(directory)
    if not re.fullmatch("[0-9a-f]{64}", expected_hash):
        raise ValueError("separately retained SHA-256 is required")
    raw = limited(directory / "manifest.json", 65536)
    if digest(raw) != expected_hash:
        raise ValueError("manifest anchor mismatch")
    m = strict_json(raw)
    if m["format"] != FORMAT:
        raise ValueError("unsupported archive")
    config_bytes = limited(directory / "config.json", 131072)
    cfg = strict_json(config_bytes)
    if digest(config_bytes) != m["config_file_sha256"] or identity(cfg) != m["config_sha256"]:
        raise ValueError("config identity mismatch")
    # Replay is allowed only under this installed, explicitly versioned normalizer.
    from .config import ROOT
    current = "setl8-verifier-normalizer-v1:" + digest((ROOT / "verifier/normalize.py").read_bytes())
    if cfg["normalizer_id"] != current or m["normalizer_id"] != current:
        raise ValueError("normalizer version unavailable; retain the matching source release")
    through = int(m["through"])
    if not 1 <= through <= 100000 or not 256 <= cfg["max_body_bytes"] <= 8 * 1024**2:
        raise ValueError("archive bound exceeded")
    import hashlib
    aggregate, seen_blobs = hashlib.sha256(), set()
    total = 0
    with tempfile.TemporaryDirectory(prefix="setl8-verifier-replay-", dir=Path(tempfile.gettempdir()).resolve()) as tmp:
        replay_cfg = cfg | {"data_dir": tmp}
        replay = Store(replay_cfg)
        try:
            with safe_path(directory / "captures.jsonl").open("rb") as f:
                for seq in range(1, through + 1):
                    line = f.readline(1024 * 1024 + 1)
                    if not line.endswith(b"\n") or len(line) > 1024 * 1024:
                        raise ValueError("missing, truncated or oversized capture record")
                    total += len(line)
                    if total > 2 * cfg["max_db_bytes"]:
                        raise ValueError("archive size bound")
                    aggregate.update(line)
                    record = strict_json(line)
                    if record["seq"] != str(seq) or not re.fullmatch("[0-9a-f]{64}", record["body_sha256"]):
                        raise ValueError("prefix sequence/blob identity mismatch")
                    body = limited(directory / "blobs" / (record["body_sha256"] + ".bin"), cfg["max_body_bytes"])
                    headers = base64.b64decode(record["headers_base64"], validate=True)
                    if len(headers) > 131072 or digest(headers) != record["headers_sha256"] or digest(body) != record["body_sha256"]:
                        raise ValueError("raw content hash mismatch")
                    seen_blobs.add(record["body_sha256"] + ".bin")
                    _, ch = replay.append(record["request_key"], record["envelope"], body, headers)
                    if ch != record["chain_sha256"]:
                        raise ValueError("capture chain mismatch")
                    replay.normalize_one()
                    actual = replay.db.execute("SELECT value,value_hash FROM results WHERE seq=?", (seq,)).fetchone()
                    if actual[0] != canonical(record["normalization"]) or actual[1] != record["normalization_sha256"]:
                        raise ValueError("deterministic normalization mismatch")
                if f.read(1):
                    raise ValueError("extra records beyond fixed prefix")
            if aggregate.hexdigest() != m["captures_sha256"] or replay.get(through)["chain_hash"] != m["chain_tip_sha256"]:
                raise ValueError("archive aggregate/tip mismatch")
            if len(seen_blobs) != int(m["blob_count"]) or set(p.name for p in (directory / "blobs").iterdir()) != seen_blobs:
                raise ValueError("unexpected/missing blob files")
            if set(p.name for p in directory.iterdir()) != {"manifest.json", "config.json", "captures.jsonl", "blobs"}:
                raise ValueError("unexpected archive files")
            return {"format": FORMAT, "integrity": "verified", "deterministic_replay": "matched", "through": str(through),
                    "manifest_sha256": expected_hash, "evidence_class": cfg["evidence_class"],
                    "market_coverage": "unknown", "account_verdict": "unavailable"}
        finally:
            replay.close()
