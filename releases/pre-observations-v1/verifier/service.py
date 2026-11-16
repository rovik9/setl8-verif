import signal
import threading
import uuid
from .store import Store
from .cooldown import SystemClock, ProviderGate, POLICY
from .transport import ROUTES, fetch
from .util import strict_json


def marker(store, kind, detail, *, clock=None, **extra):
    clock = clock or SystemClock()
    return store.append(uuid.uuid4().hex, {"kind": kind, "detail": detail, "recv_ns": str(clock.wall_ns()), **extra})


def recover(store, clock=None):
    # One request at a time, so an interrupted recorder can leave at most one in flight.
    pending = store.db.execute("SELECT request_id,started_seq FROM requests WHERE completed_seq IS NULL LIMIT 2").fetchall()
    for row in pending:
        marker(store, "request_interrupted", "completion unknown after process interruption; no reconstructed response", clock=clock, request_id=row[0], started_seq=str(row[1]))
    previous = store.db.execute("SELECT run_id FROM runs WHERE state='running' LIMIT 2").fetchall()
    for row in previous:
        marker(store, "unclean_restart", "previous session ended without a durable stop receipt", clock=clock, run_id=row[0])
        with store.transaction():
            store.db.execute("UPDATE runs SET state='interrupted',detail='recovered; exact stop time unknown' WHERE run_id=?", (row[0],))
    store.drain()


def retry_delay(cfg, attempt):
    # This is only the bounded transient-error backoff. Retry-After is never
    # converted to a sleep budget; it is enforced by the durable provider gate.
    return min(cfg["retry_cap_ms"], cfg["retry_base_ms"] * 2**attempt) / 1000


def run(cfg, duration, cycles=None, stop=None, acquire=fetch, clock=None):
    if not 0 < duration <= 86400 or cycles is not None and not 1 <= cycles <= 10000:
        raise ValueError("recording duration/cycle bound")
    if cfg["evidence_class"] != "actual_public_acquisition" and acquire is fetch:
        raise ValueError("actual transport requires actual_public_acquisition labeling")
    if cfg.get("cooldown_policy") != POLICY:
        raise ValueError("recording requires the corrected durable provider cooldown policy and a new v2 store")
    clock = clock or SystemClock()
    stop = stop or threading.Event()
    store, run_id = Store(cfg), uuid.uuid4().hex
    deadline = clock.monotonic() + duration
    old_signals = {}
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGINT):
            old_signals[sig] = signal.signal(sig, lambda *_: stop.set())
    try:
        with store.writer():
            recover(store, clock)
            gate = ProviderGate(store, clock)
            prior = strict_json(store.get(store.tip())["envelope"])["recv_ns"] if store.tip() else None
            marker(store, "session_start", "poll snapshots only; prior and between-poll coverage unknown", clock=clock, run_id=run_id, previous_receipt_ns=prior)
            with store.transaction():
                store.db.execute("INSERT INTO runs VALUES(?, 'running', ?, NULL, '')", (run_id, str(clock.wall_ns())))
            completed, state = 0, "stopped"
            try:
                while not stop.is_set() and clock.monotonic() < deadline and (cycles is None or completed < cycles):
                    cycle_start = clock.monotonic()
                    deferred_evidence = set()
                    def deferred(provider):
                        decision = gate.deferred(provider)
                        if decision is not None and provider not in deferred_evidence:
                            marker(store, "provider_acquisition_deferred", "provider-wide cooldown; no network request made", clock=clock,
                                   run_id=run_id, deferred_routes=[r[0] for r in ROUTES[provider]], **decision)
                            store.drain(cfg["normalize_batch"])
                            deferred_evidence.add(provider)
                        return decision is not None
                    for provider in cfg["providers"]:
                        if stop.is_set() or clock.monotonic() >= deadline:
                            break
                        if deferred(provider):
                            continue
                        for route in ROUTES[provider]:
                            operation = uuid.uuid4().hex
                            for attempt in range(cfg["max_attempts"]):
                                if stop.is_set() or clock.monotonic() >= deadline or deferred(provider):
                                    break
                                # Backpressure: no new network request while normalization is behind.
                                store.drain(cfg["normalize_batch"])
                                if store.tip() != store.cursor():
                                    raise ValueError("normalization backlog reached; acquisition stopped")
                                store.capacity()
                                request_id = uuid.uuid4().hex
                                marker(store, "request_started", "response completion pending", clock=clock, request_id=request_id, provider=provider,
                                       route=route[0], endpoint=route[2], operation_id=operation, attempt=str(attempt))
                                meta, body, headers = acquire(route, cfg, stop)
                                meta.update(provider=provider, request_id=request_id, operation_id=operation, attempt=str(attempt), run_id=run_id)
                                store.append(request_id, meta, body, headers)
                                gate.deferred(provider)  # establish a session monotonic floor at receipt
                                store.drain(cfg["normalize_batch"])
                                if meta["error"] is None and meta["status"] == 200:
                                    break
                                if meta["status"] == 403 or meta["status"] not in (None, 408, 429) and (meta["status"] or 0) < 500:
                                    break
                                if deferred(provider) or attempt + 1 >= cfg["max_attempts"]:
                                    break
                                delay = retry_delay(cfg, attempt)
                                marker(store, "retry_gap", "request failed; no reconstructed prices", clock=clock, provider=provider, operation_id=operation)
                                clock.wait(stop, min(delay, max(0, deadline-clock.monotonic())))
                    completed += 1
                    if cycles is None or completed < cycles:
                        clock.wait(stop, max(0, min(cfg["interval_ms"]/1000 - (clock.monotonic()-cycle_start), deadline-clock.monotonic())))
            except BaseException as e:
                state = "failed"
                try:
                    marker(store, "operational_failure", type(e).__name__, clock=clock, run_id=run_id)
                except Exception:
                    pass  # DB unavailable means no durable failure/stop claim.
                raise
            finally:
                # If this fails, the run deliberately remains uncertain until recovery.
                marker(store, "session_end", "controlled stop; tail/interval market coverage unknown", clock=clock, run_id=run_id)
                store.drain()
                with store.transaction():
                    store.db.execute("UPDATE runs SET state=?,stopped_ns=?,detail=? WHERE run_id=?",
                                     (state, str(clock.wall_ns()), "signal" if stop.is_set() else "bounded completion", run_id))
            return {"run_id": run_id, "state": state, "cycles": str(completed), "raw_through": str(store.tip()), "normalized_through": str(store.cursor())}
    finally:
        store.close()
        for sig, old in old_signals.items():
            signal.signal(sig, old)


def health(store, limit=100):
    if not 1 <= limit <= 100:
        raise ValueError("diagnostic limit 1..100")
    tip, cursor = store.tip(), store.cursor()
    rows = store.db.execute("SELECT value FROM results ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
    counts, samples = {}, 0
    for row in rows:
        result = strict_json(row[0])
        samples += len(result["samples"])
        for x in result["issues"]:
            counts[x["code"]] = counts.get(x["code"], 0) + 1
    runs = [dict(row) for row in store.db.execute("SELECT * FROM runs ORDER BY started_ns DESC LIMIT 5")]
    cooldowns = [dict(provider=row[0], trigger_seq=str(row[1]), decision=strict_json(row[2]))
                 for row in store.db.execute("SELECT provider,trigger_seq,decision FROM provider_cooldowns ORDER BY provider LIMIT 3")]
    return {"format": "setl8-verifier-health-v1", "storage_readable": True, "raw_through": str(tip),
            "normalized_through": str(cursor), "backlog": str(tip-cursor), "recent_results_inspected": str(len(rows)),
            "diagnostics_truncated": cursor > len(rows), "recent_sample_count": str(samples), "recent_issues": counts,
            "runs": runs, "provider_cooldowns": cooldowns, "run_state_is_last_durable_observation": True,
            "market_coverage": "unknown", "independent_equivalent_corroboration": "unavailable",
            "production_host_independence": "unverified", "trading_ready": False, "account_verdict": "unavailable"}
