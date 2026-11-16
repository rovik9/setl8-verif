"""One explicitly armed BTC capture burst; no admission, signing or chain action."""
from pathlib import Path
import re
import threading

from .archive import export_prefix
from .config import ROOT, identity, load
from .cooldown import SystemClock
from .observations import export_observations
from .predecessors import GuardBlocked, PredecessorGuard, accepted_inventory, ns
from .service import run
from .store import Store
from .transport import ROUTES, fetch
from .util import canonical, digest, safe_path, strict_json, write_new

FEED = "c9970690cb8f84ccf28015018833aa73ca3566177b52a85ab6f18593e45f65c8"
INSTRUMENT = "gmx:arbitrum:0x47904963fc8b2340414262125af798b9655e58cd"
AGE_NS = 15 * 10**9
ZERO_DIGEST = "0" * 64
CONTEXT = {
    "format": "setl8-btc-devnet-reviewed-context-v1",
    "genesis_hash": "EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG",
    "lev_program": "HmkvQfgCMnihGzdZE1FTKVacZN76JS9bfEu2QBJBAdvY",
    "market_address": "8VeHbnGd9jShAcj6MuxAWj1jrKZDKAnTTjNyU2138YNg",
    "market_id": "0", "symbol": "BTC", "source": "2", "feed_id": FEED,
    "max_age_seconds": "15", "deployed_market_rules_checked": True,
    "actual_signed_intent_bridge_reviewed": True,
}


def configuration(directory, evidence_class="actual_public_acquisition"):
    # load() supplies and verifies the unchanged catalog/normalizer identity.
    cfg = load(ROOT / "config/correction-2.json")
    return cfg | {"data_dir": str(safe_path(directory)), "evidence_class": evidence_class,
                  "host_failure_domain": "local-laptop-unverified", "network_provider": "host-route-unverified-at-start",
                  "providers": ["gmx"], "max_attempts": 1, "request_timeout_ms": 5000,
                  "connect_timeout_ms": 3000, "interval_ms": 5000, "max_captures": 32}


def validate_go(go, context, cfg, phase, clock):
    keys = {"format", "phase", "approval_ref", "context_sha256", "config_sha256", "issued_ns", "expires_ns"}
    if not isinstance(go, dict) or set(go) != keys or go["format"] != "setl8-btc-acquisition-go-v1" or go["phase"] != phase:
        raise GuardBlocked("explicit phase-specific acquisition GO required")
    if not isinstance(go["approval_ref"], str) or not 1 <= len(go["approval_ref"]) <= 180:
        raise GuardBlocked("missing human/Origin approval reference")
    if go["config_sha256"] != identity(cfg) or go["context_sha256"] != digest(canonical(context)):
        raise GuardBlocked("GO configuration/context hash mismatch")
    now, issued, expires = ns(str(clock.wall_ns())), ns(go["issued_ns"]), ns(go["expires_ns"])
    if not issued <= now < expires or not 0 < expires-issued <= 300 * 10**9:
        raise GuardBlocked("expired/future/overbroad acquisition GO")
    required = set(CONTEXT) | {"account", "account_config_sha256", "review_evidence_ref"}
    if not isinstance(context, dict) or set(context) != required or any(type(context[k]) is not type(v) or context[k] != v for k,v in CONTEXT.items()):
        raise GuardBlocked("reviewed actual BTC market/bridge context mismatch")
    if not isinstance(context["account"], str) or not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", context["account"]):
        raise GuardBlocked("actual account address required")
    if not re.fullmatch(r"[0-9a-f]{64}", context["account_config_sha256"]) or not isinstance(context["review_evidence_ref"], str) or not 1 <= len(context["review_evidence_ref"]) <= 180:
        raise GuardBlocked("account/configuration review evidence required")


def candidate(view, run_result, before, now):
    """A new, exact, fresh observation is evidence, never account admission."""
    events = [i for i in view["page"]["items"] if int(i["capture"]["seq"]) > before]
    responses = [i for i in events if i["kind"] == "response"]
    if [(i["provider"], i["route"]) for i in responses] != [("gmx", "tokens"), ("gmx", "tickers")]:
        return None, "two complete new GMX responses unavailable"
    if any(i["http_status"] != 200 or i["error"] is not None or i["cooldown_decision"] is not None for i in responses):
        return None, "new burst has an error/throttle/cooldown"
    metadata, ticker = responses
    for item in responses:
        if any(i["market_id"] in (None, "0") for i in item["issues"]):
            return None, "new BTC/global normalization issue"
    observations = [o for o in ticker["observations"] if o["sample"]["market_id"] == "0"]
    if len(observations) != 1:
        return None, "new BTC sample missing/ambiguous"
    observed = observations[0]
    sample = observed["sample"]
    expected = {"symbol": "BTC", "provider": "gmx", "launch_source": "2", "feed_id": FEED,
                "instrument": INSTRUMENT, "timestamp_basis": "provider_updatedAt_ms", "currency": "USD"}
    if any(sample.get(k) != v for k,v in expected.items()) or sample["duplicate_of_capture_seq"] is not None:
        return None, "BTC identity or new-source observation mismatch"
    if sample["provider_time_ns"] != sample["source_ns"]:
        return None, "provider source time absent/different"
    source, receive = ns(sample["source_ns"]), ns(sample["recv_ns"])
    if not source <= receive <= now or now-source > AGE_NS or now-receive > AGE_NS:
        return None, "BTC stale/future at completed export"
    if sample["metadata_ref"] != {"capture_seq": metadata["capture"]["seq"],
                                  "body_sha256": metadata["capture"]["body_sha256"],
                                  "chain_sha256": metadata["capture"]["chain_sha256"]}:
        return None, "new BTC metadata provenance mismatch"
    if observed["state"] != "recent_observation":
        return None, "new BTC observation not recent"
    return {"format": "setl8-btc-burst-evidence-v1", "scope": "recording_only_no_admission",
            "run_id": run_result["run_id"], "observation": observed, "cutoff": view["cutoff"],
            "evaluated_at_ns": str(now), "max_age_ns": str(AGE_NS), "canonical_unsigned_source_digest": ZERO_DIGEST,
            "backend_received_ns": None, "backend_must_recheck_age_and_actual_receipt": True,
            "account_verdict": "unavailable", "chain_finality": "unverified"}, None


def record_burst(cfg, phase, go, context, data_root, control, inventory, output, *, acquire=fetch, clock=None, stop=None):
    """At most one Open and one Close attempt. A failed attempt consumes its slot."""
    clock, stop = clock or SystemClock(), stop or threading.Event()
    if phase not in ("open", "close") or cfg != configuration(cfg["data_dir"], cfg["evidence_class"]):
        raise GuardBlocked("unreviewed phase/configuration")
    if acquire is fetch and cfg["evidence_class"] != "actual_public_acquisition":
        raise GuardBlocked("offline fixtures cannot invoke the actual transport")
    validate_go(go, context, cfg, phase, clock)
    output, control = safe_path(output), safe_path(control)
    if output.exists() or data_root not in output.parents:
        raise GuardBlocked("new output directory within the owned tree required")
    guard = PredecessorGuard(data_root, control, inventory, clock, cfg["evidence_class"])
    with guard.hold():
        attempt = control / (phase + "-attempt.json")
        if attempt.exists():
            raise GuardBlocked("this phase's single acquisition attempt was already consumed")
        owned = next((r for r in guard.receipt["stores"] if r["directory"] == cfg["data_dir"]), None)
        before = int(owned["through"]) if owned else 0
        if phase == "open" and (owned is not None or (control / "close-attempt.json").exists()):
            raise GuardBlocked("Open requires a new, unused owned operational store")
        if phase == "close":
            previous_path = control / "open-result.json"
            if not previous_path.is_file() or previous_path.stat().st_size > 65536:
                raise GuardBlocked("completed Open evidence required before Close")
            previous = strict_json(previous_path.read_bytes())
            if (previous["state"] != "new_btc_recorded" or owned is None or
                previous["through"] != owned["through"] or previous["chain_tip_sha256"] != owned["chain_tip_sha256"] or
                previous["account_context_sha256"] != digest(canonical(context))):
                raise GuardBlocked("Close owned-prefix/account context differs from completed Open")
        guard.before_request()
        validate_go(go, context, cfg, phase, clock)
        output.mkdir(mode=0o700, parents=True)
        write_new(output / "preflight.json", canonical(guard.receipt)+b"\n")
        write_new(attempt, canonical({"phase": phase, "go_sha256": digest(canonical(go)),
                                     "config_sha256": identity(cfg), "preflight": guard.receipt})+b"\n")
        calls = []
        def bounded_acquire(route, service_cfg, service_stop):
            guard.before_request()
            validate_go(go, context, cfg, phase, clock)
            if stop.is_set() or len(calls) >= 2 or route != ROUTES["gmx"][len(calls)]:
                raise GuardBlocked("cancelled/unexpected/excess provider call")
            calls.append(route[0])
            return acquire(route, service_cfg, service_stop)
        error, result = None, None
        try:
            result = run(cfg, 12, cycles=1, stop=stop, acquire=bounded_acquire, clock=clock)
        except Exception as e:
            error = type(e).__name__
        receipt = {"format": "setl8-btc-burst-result-v1", "phase": phase, "state": "acquisition_unavailable",
                   "provider_calls": calls, "error": error, "run": result,
                   "account_context_sha256": digest(canonical(context)), "through": None, "chain_tip_sha256": None,
                   "account_verdict": "unavailable", "new_canonical_admission": False}
        try:
            with guard.freeze_owned():
                store = Store(cfg, readonly=True)
                try:
                    if (store.tip() != store.cursor() or not before < store.tip() <= 32 or
                        result is not None and store.tip() != int(result["raw_through"])):
                        raise GuardBlocked("burst prefix incomplete/interposed/out of bounds")
                    if result is not None:
                        for row in store.db.execute("SELECT envelope FROM captures WHERE seq>?", (before,)):
                            meta = strict_json(row[0])
                            if meta["kind"] == "response" and (meta.get("run_id") != result["run_id"] or meta.get("body_complete") is not True):
                                if meta.get("error") is None and meta.get("status") == 200:
                                    raise GuardBlocked("successful response lacks current-run complete-body evidence")
                    exported = export_prefix(store, output / "prefix", output / "anchors/prefix.sha256")
                finally:
                    store.close()
            view = export_observations(output / "prefix", output / "anchors/prefix.sha256", limit=20,
                                       as_of_ns=str(clock.wall_ns()), max_age_ms=15000)
            receipt.update(through=view["cutoff"]["through"], chain_tip_sha256=view["cutoff"]["chain_tip_sha256"], export=exported)
            if view["page"]["has_more"]:
                raise GuardBlocked("burst output needs unexpected paging")
            evidence, reason = candidate(view, result, before, ns(str(clock.wall_ns()))) if result is not None and error is None and not stop.is_set() else (None, "recording failed/cancelled")
            write_new(output / "observations.json", canonical(view)+b"\n")
            receipt["candidate_reason"] = reason
            if evidence is not None:
                write_new(output / "btc-evidence.json", canonical(evidence)+b"\n")
                receipt["state"] = "new_btc_recorded"
        except Exception as e:
            receipt["export_error"] = type(e).__name__
        write_new(output / "result.json", canonical(receipt)+b"\n")
        write_new(control / (phase + "-result.json"), canonical(receipt)+b"\n")
        return receipt


def production_run(config_path, phase, go, context):
    cfg = load(config_path)
    if cfg != configuration(ROOT / "data/devnet-btc-on-demand-v1"):
        raise GuardBlocked("only the reviewed future operational configuration is allowed")
    return record_burst(cfg, phase, go, context, ROOT / "data", ROOT / "data/btc-go-control-v1",
                        accepted_inventory(ROOT, cfg), ROOT / "data/btc-go-control-v1" / (phase + "-evidence"))
