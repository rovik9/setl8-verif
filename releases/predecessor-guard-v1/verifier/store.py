import fcntl
import os
from pathlib import Path
import shutil
import sqlite3
import time
from contextlib import contextmanager
from .config import identity
from .cooldown import parse_cooldown
from .normalize import normalize, issue
from .util import canonical, digest, safe_path, strict_json, fsync_dir

SCHEMA = """
CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), config BLOB NOT NULL, config_hash TEXT NOT NULL);
CREATE TABLE captures (seq INTEGER PRIMARY KEY, request_key TEXT NOT NULL UNIQUE,
 envelope BLOB NOT NULL, body BLOB NOT NULL, headers BLOB NOT NULL,
 body_hash TEXT NOT NULL, headers_hash TEXT NOT NULL, chain_hash TEXT NOT NULL);
CREATE TABLE results (seq INTEGER PRIMARY KEY REFERENCES captures(seq), value BLOB NOT NULL, value_hash TEXT NOT NULL);
CREATE TABLE progress (id INTEGER PRIMARY KEY CHECK(id=1), normalized_through INTEGER NOT NULL);
INSERT INTO progress VALUES (1,0);
CREATE TABLE metadata (id INTEGER PRIMARY KEY CHECK(id=1), value BLOB NOT NULL);
CREATE TABLE samples (seq INTEGER NOT NULL REFERENCES captures(seq), ordinal INTEGER NOT NULL,
 instrument TEXT NOT NULL, source_ns TEXT NOT NULL, value TEXT NOT NULL, semantic_key TEXT NOT NULL,
 PRIMARY KEY(seq,ordinal));
CREATE INDEX sample_semantic ON samples(semantic_key,seq);
CREATE INDEX sample_time ON samples(instrument,source_ns,seq);
CREATE INDEX sample_last ON samples(instrument,seq DESC);
CREATE TABLE requests (request_id TEXT PRIMARY KEY, started_seq INTEGER NOT NULL, completed_seq INTEGER);
CREATE TABLE runs (run_id TEXT PRIMARY KEY, state TEXT NOT NULL, started_ns TEXT NOT NULL, stopped_ns TEXT, detail TEXT NOT NULL);
CREATE TABLE provider_cooldowns (provider TEXT PRIMARY KEY, trigger_seq INTEGER NOT NULL REFERENCES captures(seq), decision BLOB NOT NULL);
"""


class Store:
    def __init__(self, cfg, readonly=False):
        self.cfg, self.readonly = cfg, readonly
        self.directory = safe_path(cfg["data_dir"])
        self.path = safe_path(self.directory / "verifier.sqlite3")
        if not readonly:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if readonly:
            self.db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=cfg["db_timeout_ms"] / 1000)
        else:
            self.db = sqlite3.connect(self.path, timeout=cfg["db_timeout_ms"] / 1000)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA trusted_schema=OFF")
        self.deadline = None
        self.db.set_progress_handler(self._progress, 1000)
        try:
            if not readonly:
                # Bound database pages; WAL is checkpointed after every evidence commit.
                self.db.execute("PRAGMA journal_mode=WAL")
                self.db.execute("PRAGMA synchronous=FULL")
                self.db.execute("PRAGMA wal_autocheckpoint=32")
                self.db.execute("PRAGMA journal_size_limit=8388608")
                self.db.execute("PRAGMA max_page_count=" + str(cfg["max_db_bytes"] // 4096))
                self.db.execute("PRAGMA cache_size=-4096")
                if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone():
                    with self.writer():
                        self.db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
                        self.db.execute("INSERT INTO settings VALUES(1,?,?)", (canonical(cfg), identity(cfg)))
                        for table in ("settings", "captures", "results", "samples"):
                            for action in ("UPDATE", "DELETE"):
                                self.db.execute(f"CREATE TRIGGER immutable_{table}_{action} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'immutable evidence'); END")
                        self.db.commit()
                        fsync_dir(self.directory)
            row = self.db.execute("SELECT config_hash FROM settings WHERE id=1").fetchone()
            if row is None or row[0] != identity(cfg):
                raise ValueError("immutable configuration mismatch; select the original config or a new data directory")
        except BaseException:
            self.db.close()
            raise

    def _progress(self):
        return int(self.deadline is not None and time.monotonic() > self.deadline)

    @contextmanager
    def writer(self):
        if self.readonly:
            raise ValueError("read-only store")
        path = safe_path(self.directory / "writer.lock")
        with path.open("a+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("another recorder/normalizer owns this data directory") from None
            yield

    @contextmanager
    def transaction(self):
        self.deadline = time.monotonic() + self.cfg["db_timeout_ms"] / 1000
        try:
            self.db.execute("BEGIN IMMEDIATE")
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        finally:
            self.deadline = None

    def capacity(self):
        if shutil.disk_usage(self.directory).free < self.cfg["min_free_bytes"] + 3 * self.cfg["max_body_bytes"]:
            raise OSError("storage free-space reserve reached; acquisition stopped")
        total = sum(p.stat().st_size for p in self.directory.glob("verifier.sqlite3*") if p.is_file())
        if total + 3 * self.cfg["max_body_bytes"] > self.cfg["max_db_bytes"]:
            raise OSError("storage quota reserve reached; acquisition stopped")
        if self.tip() >= self.cfg["max_captures"]:
            raise OSError("capture quota reached; acquisition stopped")

    def tip(self):
        return self.db.execute("SELECT COALESCE(MAX(seq),0) FROM captures").fetchone()[0]

    def cursor(self):
        return self.db.execute("SELECT normalized_through FROM progress WHERE id=1").fetchone()[0]

    def append(self, request_key, meta, body=b"", headers=b""):
        if len(body) > self.cfg["max_body_bytes"] or len(headers) > 131072 or len(request_key) > 180:
            raise ValueError("capture exceeds storage bounds")
        meta = dict(meta)
        decision = None
        if meta.get("kind") == "response" and self.cfg.get("cooldown_policy"):
            decision = parse_cooldown(meta, headers, self.cfg)
            if "cooldown_decision" in meta and meta["cooldown_decision"] != decision:
                raise ValueError("cooldown decision differs from retained raw header")
            meta["cooldown_decision"] = decision
        envelope = canonical(meta)
        if len(envelope) > 16384:
            raise ValueError("capture envelope too large")
        bh, hh = digest(body), digest(headers)
        with self.transaction():
            old = self.db.execute("SELECT * FROM captures WHERE request_key=?", (request_key,)).fetchone()
            if old:
                if old["envelope"] != envelope or old["body"] != body or old["headers"] != headers:
                    raise ValueError("request identity reused for conflicting content")
                return old["seq"], old["chain_hash"]
            self.capacity()
            last = self.db.execute("SELECT seq,chain_hash FROM captures ORDER BY seq DESC LIMIT 1").fetchone()
            seq, previous = (last[0] + 1, last[1]) if last else (1, "0" * 64)
            ch = chain_hash(seq, request_key, envelope, bh, hh, previous, identity(self.cfg))
            self.db.execute("INSERT INTO captures VALUES(?,?,?,?,?,?,?,?)", (seq, request_key, envelope, body, headers, bh, hh, ch))
            if decision is not None:
                prior = self.db.execute("SELECT decision FROM provider_cooldowns WHERE provider=?", (meta["provider"],)).fetchone()
                old_decision = strict_json(prior[0]) if prior else None
                if old_decision is None or (old_decision["state"] != "blocked_manual_review" and
                    (decision["state"] == "blocked_manual_review" or int(decision["until_ns"]) > int(old_decision["until_ns"]))):
                    self.db.execute("INSERT INTO provider_cooldowns VALUES(?,?,?) ON CONFLICT(provider) DO UPDATE SET trigger_seq=excluded.trigger_seq,decision=excluded.decision",
                                    (meta["provider"], seq, canonical(decision)))
            if meta["kind"] == "request_started":
                self.db.execute("INSERT INTO requests VALUES(?,?,NULL)", (meta["request_id"], seq))
            if meta["kind"] in ("response", "request_interrupted"):
                changed = self.db.execute("UPDATE requests SET completed_seq=? WHERE request_id=? AND completed_seq IS NULL", (seq, meta["request_id"])).rowcount
                if changed != 1:
                    raise ValueError("response has no open durable request")
        # No caller acknowledgement is returned until COMMIT has succeeded.
        self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")
        return seq, ch

    def get(self, seq):
        row = self.db.execute("SELECT * FROM captures WHERE seq=?", (seq,)).fetchone()
        if not row or digest(row["body"]) != row["body_hash"] or digest(row["headers"]) != row["headers_hash"]:
            raise ValueError("missing or corrupt raw evidence")
        prior = self.db.execute("SELECT chain_hash FROM captures WHERE seq=?", (seq-1,)).fetchone() if seq > 1 else None
        if seq > 1 and prior is None:
            raise ValueError("missing preceding raw evidence")
        expected = chain_hash(seq, row["request_key"], row["envelope"], row["body_hash"], row["headers_hash"], prior[0] if prior else "0"*64, identity(self.cfg))
        if expected != row["chain_hash"]:
            raise ValueError("raw envelope/chain integrity mismatch")
        return row

    def normalize_one(self):
        with self.transaction():
            seq = self.cursor() + 1
            if seq > self.tip():
                return False
            row = self.get(seq)
            meta = strict_json(row["envelope"])
            cached = self.db.execute("SELECT value FROM metadata WHERE id=1").fetchone()
            result, tokens = normalize(meta, row["body"], self.cfg, strict_json(cached[0]) if cached else None)
            if tokens is not None:
                value = {"tokens": tokens, "ref": {"capture_seq": str(seq), "body_sha256": row["body_hash"], "chain_sha256": row["chain_hash"]}}
                self.db.execute("INSERT INTO metadata VALUES(1,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value", (canonical(value),))
            for ordinal, sample in enumerate(result["samples"]):
                inst, ts, val = sample["instrument"], sample["source_ns"], sample["price_e18"]
                # Without provider time a new receipt cannot be proved to be a duplicate tick.
                semantic = digest(canonical([inst, ts, val, None if sample["provider_time_ns"] else seq]))
                old = self.db.execute("SELECT seq FROM samples WHERE semantic_key=? ORDER BY seq LIMIT 1", (semantic,)).fetchone()
                sample["duplicate_of_capture_seq"] = str(old[0]) if old else None
                if old:
                    result["issues"].append(issue("semantic_duplicate", str(old[0]), sample["market_id"]))
                conflict = self.db.execute("SELECT seq FROM samples WHERE instrument=? AND source_ns=? AND value<>? LIMIT 1", (inst, ts, val)).fetchone()
                if conflict and sample["provider_time_ns"]:
                    result["issues"].append(issue("same_timestamp_price_conflict", str(conflict[0]), sample["market_id"]))
                last = self.db.execute("SELECT source_ns FROM samples WHERE instrument=? ORDER BY seq DESC LIMIT 1", (inst,)).fetchone()
                if last and int(ts) < int(last[0]):
                    result["issues"].append(issue("source_time_regression", last[0], sample["market_id"]))
                self.db.execute("INSERT INTO samples VALUES(?,?,?,?,?,?)", (seq, ordinal, inst, ts, val, semantic))
            encoded = canonical(result)
            self.db.execute("INSERT INTO results VALUES(?,?,?)", (seq, encoded, digest(encoded)))
            self.db.execute("UPDATE progress SET normalized_through=? WHERE id=1", (seq,))
        return True

    def drain(self, limit=None):
        count = 0
        while (limit is None or count < limit) and self.normalize_one():
            count += 1
        self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")
        return count

    def close(self):
        self.db.close()


def chain_hash(seq, key, envelope, body_hash, headers_hash, previous, config_hash):
    return digest(canonical({"format": "setl8-verifier-chain-v1", "seq": str(seq), "request_key": key,
                             "envelope_sha256": digest(envelope), "body_sha256": body_hash,
                             "headers_sha256": headers_hash, "previous": previous, "config_sha256": config_hash}))
