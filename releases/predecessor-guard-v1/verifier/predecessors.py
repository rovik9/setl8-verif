"""Bounded predecessor inventory and read-only provider-cooldown validation.

The guard coordinates cooperating runners; ordinary Store writers are fenced by
their existing locks. It does not claim protection from a privileged file editor.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import os
from pathlib import Path
import re
import sqlite3
import time

from .config import identity
from .cooldown import MAX_NS, POLICY, PROVIDERS, SystemClock, parse_cooldown
from .store import chain_hash
from .util import canonical, digest, safe_path, strict_json

MAX_DIRS = 256
MAX_STORES = 16
MAX_RECORDS = 256
MAX_BYTES = 32 * 1024**2
MAX_DB_BYTES = 128 * 1024**2
CHECK_SECONDS = 5


class GuardBlocked(ValueError):
    pass


@dataclass(frozen=True)
class Predecessor:
    directory: Path
    config_sha256: str
    through: int | None = None
    chain_tip: str | None = None
    legacy: bool = False
    owned: bool = False


def ns(value):
    if type(value) is not str or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value) or int(value) > MAX_NS:
        raise GuardBlocked("uninterpretable clock/deadline")
    return int(value)


def discover(data_root):
    """Find every SQLite store and orphan store sidecar within the owned tree."""
    found, visited, entries = set(), 0, 0
    pending = [safe_path(data_root)]
    while pending:
        current = pending.pop()
        visited += 1
        if visited > MAX_DIRS:
            raise GuardBlocked("inventory enumeration bound")
        with os.scandir(current) as directory:
            for item in directory:
                entries += 1
                if entries > 4096:
                    raise GuardBlocked("inventory enumeration bound")
                if item.is_symlink():
                    raise GuardBlocked("inventory symlink")
                if item.is_dir(follow_symlinks=False):
                    pending.append(Path(item.path))
                elif item.name in ("verifier.sqlite3", "verifier.sqlite3-wal", "verifier.sqlite3-shm", "verifier.sqlite3-journal", "writer.lock"):
                    found.add(current)
        if len(found) > MAX_STORES:
            raise GuardBlocked("store inventory bound")
    return found


def stronger(old, new):
    return old is None or (old[1]["state"] != "blocked_manual_review" and
                          (new[1]["state"] == "blocked_manual_review" or ns(new[1]["until_ns"]) > ns(old[1]["until_ns"])))


def inspect_locked(entry, directory, deadline, now, expected_class, budget):
    for name in ("verifier.sqlite3-wal", "verifier.sqlite3-journal"):
        p = safe_path(directory / name)
        if p.exists() and (not p.is_file() or p.stat().st_size):
            raise GuardBlocked("nonempty WAL/journal; consistent read unavailable")
    path = safe_path(directory / "verifier.sqlite3")
    if not path.is_file() or path.stat().st_size > MAX_DB_BYTES:
        raise GuardBlocked("missing/oversize store")
    db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=0.05)
    db.row_factory = sqlite3.Row
    db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        setting = db.execute("SELECT config,config_hash FROM settings WHERE id=1").fetchone()
        if setting is None or len(setting[0]) > 131072:
            raise GuardBlocked("unknown store configuration")
        cfg = strict_json(setting[0])
        if identity(cfg) != setting[1] or safe_path(cfg["data_dir"]) != directory:
            raise GuardBlocked("store configuration identity/path mismatch")
        if entry is None:
            if cfg.get("evidence_class") == "fixture":
                return {"directory": str(directory), "classification": "excluded_fixture"}
            raise GuardBlocked("unregistered actual/unknown store")
        if setting[1] != entry.config_sha256 or cfg.get("evidence_class") != expected_class:
            raise GuardBlocked("registered store identity/evidence-class mismatch")
        if not entry.legacy and cfg.get("cooldown_policy") != POLICY:
            raise GuardBlocked("unknown cooldown policy")
        if db.execute("SELECT 1 FROM requests WHERE completed_seq IS NULL LIMIT 1").fetchone() or db.execute("SELECT 1 FROM runs WHERE state='running' LIMIT 1").fetchone():
            raise GuardBlocked("unfinished predecessor request/run")
        tip = db.execute("SELECT COALESCE(MAX(seq),0) FROM captures").fetchone()[0]
        cursor = db.execute("SELECT normalized_through FROM progress WHERE id=1").fetchone()[0]
        if type(tip) is not int or not 0 <= tip <= MAX_RECORDS or cursor != tip or entry.through is not None and tip != entry.through:
            raise GuardBlocked("prefix/cursor/pinned cutoff mismatch")
        previous, latest, decisions = "0" * 64, 0, {}
        rows = db.execute("SELECT * FROM captures ORDER BY seq")
        count = 0
        for seq, row in enumerate(rows, 1):
            count += 1
            if time.monotonic() > deadline:
                raise GuardBlocked("preflight time bound")
            budget[0] += len(row["body"]) + len(row["headers"]) + len(row["envelope"])
            if seq > MAX_RECORDS or budget[0] > MAX_BYTES or len(row["envelope"]) > 16384 or len(row["headers"]) > 131072 or len(row["body"]) > 8 * 1024**2:
                raise GuardBlocked("preflight raw byte/record bound")
            if row["seq"] != seq or digest(row["body"]) != row["body_hash"] or digest(row["headers"]) != row["headers_hash"]:
                raise GuardBlocked("raw content/sequence integrity mismatch")
            expected = chain_hash(seq, row["request_key"], row["envelope"], row["body_hash"], row["headers_hash"], previous, setting[1])
            if expected != row["chain_hash"]:
                raise GuardBlocked("raw chain integrity mismatch")
            previous = expected
            meta = strict_json(row["envelope"])
            latest = max(latest, ns(meta["recv_ns"]))
            if now < latest:
                raise GuardBlocked("receive clock regressed")
            if meta["kind"] == "response":
                if meta.get("provider") not in PROVIDERS:
                    raise GuardBlocked("unknown provider scope")
                policy_cfg = {"minimum_cooldown_ms": 1000, "missing_retry_after_ms": 60000} | cfg
                decision = parse_cooldown(meta, row["headers"], policy_cfg)
                if entry.legacy:
                    if decision is not None:
                        raise GuardBlocked("legacy history contains cooldown requiring review")
                elif "cooldown_decision" not in meta or meta["cooldown_decision"] != decision:
                    raise GuardBlocked("retained cooldown differs from raw policy decision")
                if decision is not None:
                    new = (seq, decision)
                    if stronger(decisions.get(meta["provider"]), new):
                        decisions[meta["provider"]] = new
        if count != tip or entry.chain_tip is not None and previous != entry.chain_tip:
            raise GuardBlocked("pinned raw chain tip mismatch")
        if not entry.legacy:
            projection = {}
            for row in db.execute("SELECT provider,trigger_seq,decision FROM provider_cooldowns LIMIT 4"):
                projection[row[0]] = (row[1], strict_json(row[2]))
            if projection != decisions:
                raise GuardBlocked("cooldown projection missing/extra/different raw trigger")
        for provider, (seq, decision) in decisions.items():
            if decision["state"] == "blocked_manual_review":
                raise GuardBlocked("provider manual-review block: " + provider)
            if now < ns(decision["observed_ns"]) or now < ns(decision["until_ns"]):
                raise GuardBlocked("provider cooldown active/regressed: " + provider)
        return {"directory": str(directory), "classification": expected_class, "config_sha256": setting[1],
                "through": str(tip), "chain_tip_sha256": previous, "latest_receive_ns": str(latest),
                "cooldowns": [{"provider": p, "trigger_seq": str(v[0]), "decision": v[1]} for p, v in sorted(decisions.items())],
                "legacy_no_cooldown_bearing_response": entry.legacy}
    finally:
        db.close()


class PredecessorGuard:
    def __init__(self, data_root, control, inventory, clock=None, evidence_class="actual_public_acquisition"):
        self.root, self.control = safe_path(data_root), safe_path(control)
        self.inventory = {safe_path(e.directory): e for e in inventory}
        if len(self.inventory) != len(inventory) or not 1 <= len(inventory) <= MAX_STORES:
            raise GuardBlocked("invalid/duplicate inventory")
        if sum(e.owned for e in inventory) != 1:
            raise GuardBlocked("exactly one declared future owned store required")
        if self.root not in self.control.parents or any(self.root not in p.parents for p in self.inventory):
            raise GuardBlocked("guard paths must remain in the declared data tree")
        for e in inventory:
            if not re.fullmatch(r"[0-9a-f]{64}", e.config_sha256) or e.legacy and (e.through is None or e.chain_tip is None):
                raise GuardBlocked("unpinned identity/legacy history")
        self.clock, self.evidence_class = clock or SystemClock(), evidence_class
        self.held = False

    @contextmanager
    def hold(self):
        self.control.mkdir(mode=0o700, parents=True, exist_ok=True)
        with ExitStack() as stack:
            global_lock = stack.enter_context(safe_path(self.control / "guard.lock").open("a+b"))
            try:
                fcntl.flock(global_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                deadline, now, budget = time.monotonic() + CHECK_SECONDS, ns(str(self.clock.wall_ns())), [0]
                found = discover(self.root)
                for p, e in self.inventory.items():
                    if p not in found and (not e.owned or p.exists()):
                        raise GuardBlocked("missing/partial registered predecessor")
                reports, owned_lock = [], None
                for directory in sorted(found):
                    if time.monotonic() > deadline:
                        raise GuardBlocked("preflight time bound")
                    lock = stack.enter_context(safe_path(directory / "writer.lock").open("rb"))
                    fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    entry = self.inventory.get(directory)
                    reports.append(inspect_locked(entry, directory, deadline, now, self.evidence_class, budget))
                    if entry is not None and entry.owned:
                        owned_lock = lock
                if discover(self.root) != found:
                    raise GuardBlocked("inventory changed during preflight")
                self.known, self.last_wall, self.held = found, now, True
                self.latest = max((ns(r["latest_receive_ns"]) for r in reports if "latest_receive_ns" in r), default=0)
                self.receipt = {"format": "setl8-verifier-predecessor-guard-v1", "checked_at_ns": str(now),
                                "stores": reports, "declared_owned_store": str(next(p for p,e in self.inventory.items() if e.owned)),
                                "predecessor_shared_locks_held": True, "raw_bytes_checked": str(budget[0])}
                # The ordinary service takes this store's EX writer lock itself,
                # and its durable ProviderGate rechecks it before each route.
                # Keep all predecessor locks and the global runner lock held.
                if owned_lock is not None:
                    fcntl.flock(owned_lock, fcntl.LOCK_UN)
                yield self
            except (OSError, sqlite3.DatabaseError, KeyError, TypeError) as e:
                raise GuardBlocked("unknown/busy/inconsistent predecessor: " + type(e).__name__) from e
            finally:
                self.held = False

    def before_request(self):
        if not self.held:
            raise GuardBlocked("predecessor locks are not held")
        now = ns(str(self.clock.wall_ns()))
        if now < max(self.latest, self.last_wall):
            raise GuardBlocked("clock regressed during guarded acquisition")
        self.last_wall = now
        owned = next(p for p,e in self.inventory.items() if e.owned)
        if discover(self.root) - {owned} != self.known - {owned}:
            raise GuardBlocked("new/unknown store appeared during guarded acquisition")

    @contextmanager
    def freeze_owned(self):
        if not self.held:
            raise GuardBlocked("predecessor locks are not held")
        owned = next(p for p,e in self.inventory.items() if e.owned)
        with safe_path(owned / "writer.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            for name in ("verifier.sqlite3-wal", "verifier.sqlite3-journal"):
                path = safe_path(owned / name)
                if path.exists() and path.stat().st_size:
                    raise GuardBlocked("owned export has a nonempty WAL/journal")
            yield


def accepted_inventory(root, owned_cfg):
    """Fixed accepted ancestors plus exactly one separately owned future store."""
    definitions = (
        ("verifier-local", "evidence/public-final", "cd9a7dc3a1ce2d8ea7b8bcdf1de4011344d02504ad3d63af820ab6c2f3e8a2ca", True),
        ("verifier-correction-1", "evidence/warp-retry-20261025T200211Z-875000/prefix", "505c1b6fbed44c11749ee914c5043fc7c09b47fcf96404ba761baadeaf31fb48", False),
        ("verifier-normalizer-v2", "evidence/correction-2/actual-prefix", "819ddac2aaf38448384886edf0578d09cffe5ac7dad934085b74f8f04ea84b04", False))
    result = []
    for name, archive, anchor, legacy in definitions:
        path = safe_path(root / archive / "manifest.json")
        if not path.is_file() or path.stat().st_size > 65536:
            raise GuardBlocked("accepted predecessor manifest missing/oversize")
        raw = path.read_bytes()
        if len(raw) > 65536 or digest(raw) != anchor:
            raise GuardBlocked("accepted predecessor manifest changed")
        m = strict_json(raw)
        result.append(Predecessor(root / "data" / name, m["config_sha256"], int(m["through"]), m["chain_tip_sha256"], legacy))
    result.append(Predecessor(Path(owned_cfg["data_dir"]), identity(owned_cfg), owned=True))
    return result
