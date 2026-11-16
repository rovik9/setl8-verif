"""Bounded, read-only consumer view of an anchored immutable evidence prefix.

Inputs are copied to private bounded scratch space, then the existing verifier
checks hashes and deterministically replays them. No retained store is opened.
"""
import base64
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from .archive import FORMAT as ARCHIVE_FORMAT, limited
from .config import ROOT, BOUNDS, CATALOG_HASH
from .util import canonical, digest, safe_path, strict_json

FORMAT = "setl8-verifier-observations-v1"
MAX_RECORDS = 256
MAX_INPUT_BYTES = 16 * 1024**2
MAX_CAPTURES_BYTES = 4 * 1024**2
MAX_PAGE = 20
MAX_OUTPUT_BYTES = 1024**2
VERIFY_TIMEOUT_SECONDS = 15
MAX_NS = 2**63 - 1
PRICE_ROUTES = {"gmx": "tickers", "hyperliquid": "xyz_contexts"}
GAP_CODES = {"acquisition_gap", "malformed_response", "market_parse_failure",
             "metadata_identity_missing_or_ambiguous", "missing_or_invalid_provider_timestamp",
             "unsupported_content_encoding"}
GAP_KINDS = {"request_interrupted", "retry_gap", "provider_acquisition_deferred",
             "unclean_restart", "operational_failure"}


def integer(value, name, maximum=MAX_NS):
    if type(value) is not str or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value) or int(value) > maximum:
        raise ValueError("invalid " + name + "; expected bounded canonical decimal string")
    return int(value)


def entries(path, maximum):
    result = set()
    for p in path.iterdir():
        if len(result) >= maximum or p.is_symlink():
            raise ValueError("archive directory bound or symlink")
        result.add(p.name)
    return result


def staged(directory, expected, scratch):
    """Bound bytes and record count before any SQLite replay or JSONL scan."""
    if entries(directory, 4) != {"manifest.json", "config.json", "captures.jsonl", "blobs"}:
        raise ValueError("unexpected archive files")
    manifest_raw = limited(directory / "manifest.json", 65536)
    if digest(manifest_raw) != expected:
        raise ValueError("manifest anchor mismatch")
    manifest = strict_json(manifest_raw)
    if manifest["format"] != ARCHIVE_FORMAT:
        raise ValueError("unsupported archive")
    through = integer(manifest["through"], "archive cutoff", MAX_RECORDS)
    if through == 0:
        raise ValueError("nonempty prefix required")
    cfg_raw = limited(directory / "config.json", 131072)
    raw = limited(directory / "captures.jsonl", MAX_CAPTURES_BYTES)
    lines = raw.splitlines(keepends=True)
    if len(lines) != through or any(not x.endswith(b"\n") or len(x) > 1024**2 for x in lines):
        raise ValueError("prefix count/record bound")
    records = [strict_json(x) for x in lines]
    blobs = set()
    for seq, record in enumerate(records, 1):
        if record["seq"] != str(seq) or not re.fullmatch(r"[0-9a-f]{64}", record["body_sha256"]):
            raise ValueError("prefix sequence/blob identity mismatch")
        blobs.add(record["body_sha256"] + ".bin")
    if entries(safe_path(directory / "blobs"), MAX_RECORDS) != blobs:
        raise ValueError("unexpected/missing blob files")
    dest = scratch / "prefix"
    (dest / "blobs").mkdir(parents=True)
    total = len(manifest_raw) + len(cfg_raw) + len(raw)
    if total > MAX_INPUT_BYTES:
        raise ValueError("archive byte bound")
    for name, data in (("manifest.json", manifest_raw), ("config.json", cfg_raw), ("captures.jsonl", raw)):
        (dest / name).write_bytes(data)
    for name in sorted(blobs):
        body = limited(directory / "blobs" / name, min(8 * 1024**2, MAX_INPUT_BYTES - total))
        total += len(body)
        if total > MAX_INPUT_BYTES:
            raise ValueError("archive byte bound")
        (dest / "blobs" / name).write_bytes(body)
    cfg = strict_json(cfg_raw)
    for name, (low, high) in BOUNDS.items():
        if type(cfg.get(name)) is not int or not low <= cfg[name] <= high:
            raise ValueError("archive configuration bound: " + name)
    catalog_raw = (ROOT / "config/markets.json").read_bytes()
    if digest(catalog_raw) != CATALOG_HASH or cfg["catalog"] != strict_json(catalog_raw):
        raise ValueError("unsupported market identity catalog")
    if cfg["providers"] != list(dict.fromkeys(cfg["providers"])) or set(cfg["providers"]) - {"gmx", "hyperliquid", "kraken_context"}:
        raise ValueError("unsupported provider scope")
    (scratch / "anchor.sha256").write_text(expected + "\n", encoding="ascii")
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONNOUSERSITE="1",
               PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(scratch))
    try:
        result = subprocess.run([sys.executable, "-m", "verifier", "verify", str(dest),
                                 "--anchor", str(scratch / "anchor.sha256")], cwd=ROOT,
                                env=env, capture_output=True, timeout=VERIFY_TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("archive verification time budget exceeded; no observation export") from None
    if result.returncode or len(result.stdout) > 4096:
        raise ValueError("archive integrity/deterministic replay failed; no observation export")
    checked = strict_json(result.stdout)
    if checked.get("manifest_sha256") != expected or checked.get("deterministic_replay") != "matched":
        raise ValueError("archive verification did not establish the requested anchor")
    # Consume exactly the privately staged bytes that were verified, not a
    # second read of a source archive which could have changed during replay.
    for record, line in zip(records, lines):
        record["record_sha256"] = digest(line)
    return manifest, cfg, records, total


def provenance(record):
    return {k: record[k] for k in ("seq", "request_key", "body_sha256", "headers_sha256",
                                  "chain_sha256", "normalization_sha256", "record_sha256")}


def age(timestamp, as_of, threshold):
    if timestamp is None:
        return {"state": "unavailable", "age_ns": None}
    delta = as_of - integer(timestamp, "observation time")
    return {"state": "future" if delta < 0 else "stale" if delta > threshold else "recent",
            "age_ns": str(delta)}


def observation(record, sample, as_of, threshold):
    receive = age(sample["recv_ns"], as_of, threshold)
    provider = age(sample["provider_time_ns"], as_of, threshold)
    states = {receive["state"], provider["state"]}
    state = "stale" if "stale" in states else "incomplete" if states != {"recent"} else "recent_observation"
    return {"sample": sample, "capture": provenance(record), "state": state,
            "receive_age": receive, "provider_age": provider}


def cooldown_view(record, as_of):
    if record is None:
        return {"state": "none_recorded", "decision": None, "capture": None}
    decision = record["envelope"]["cooldown_decision"]
    state = ("blocked_manual_review" if decision["state"] == "blocked_manual_review" else
             "clock_regressed" if as_of < int(decision["observed_ns"]) else
             "deferred" if as_of < int(decision["until_ns"]) else "elapsed_by_wall_clock")
    return {"state": state, "decision": decision, "capture": provenance(record)}


def summarize(cfg, records, as_of, threshold):
    latest, responses, http_success, price_success, price_responses, cooldowns = {}, {}, {}, {}, {}, {}
    issues, kinds = Counter(), Counter()
    gap_records, acquisition_errors = 0, 0
    pending = {}
    last_session = None
    for record in records:
        meta, norm = record["envelope"], record["normalization"]
        kinds[meta["kind"]] += 1
        issues.update(i["code"] for i in norm["issues"])
        if meta["kind"] in GAP_KINDS or any(i["code"] in GAP_CODES for i in norm["issues"]):
            gap_records += 1
        if meta["kind"] in ("session_start", "session_end", "unclean_restart"):
            last_session = record
        provider = meta.get("provider")
        if meta["kind"] == "request_started":
            pending[meta["request_id"]] = record
        if meta["kind"] in ("response", "request_interrupted"):
            pending.pop(meta["request_id"], None)
        if meta["kind"] == "response":
            if meta.get("error") is not None or meta.get("status") != 200:
                acquisition_errors += 1
            responses[provider] = record
            if meta.get("status") == 200 and meta.get("error") is None:
                http_success[provider] = record
            if meta.get("route") == PRICE_ROUTES.get(provider):
                price_responses[provider] = record
            decision = meta.get("cooldown_decision")
            prior = cooldowns.get(provider)
            old = prior["envelope"]["cooldown_decision"] if prior else None
            if decision and (old is None or (old["state"] != "blocked_manual_review" and
                    (decision["state"] == "blocked_manual_review" or int(decision["until_ns"]) > int(old["until_ns"])) )):
                cooldowns[provider] = record
        for sample in norm["samples"]:
            # Context prices cannot fill launch observation coverage.
            if sample["provider"] not in PRICE_ROUTES:
                continue
            latest[sample["market_id"]] = observation(record, sample, as_of, threshold)
            price_success[sample["provider"]] = record
    providers = []
    for provider in cfg["providers"]:
        response = responses.get(provider)
        def receipt(record):
            return None if record is None else {"recv_ns": record["envelope"]["recv_ns"], "capture": provenance(record)}
        providers.append({"provider": provider, "last_http_success": receipt(http_success.get(provider)),
                          "last_launch_price_success": receipt(price_success.get(provider)),
                          "last_response": None if response is None else {
                              **receipt(response), "route": response["envelope"]["route"],
                              "http_status": response["envelope"].get("status"), "error": response["envelope"].get("error")},
                          "cooldown": cooldown_view(cooldowns.get(provider), as_of)})
    provider_views = {p["provider"]: p for p in providers}
    markets = []
    for market in cfg["catalog"]["markets"]:
        provider = {"2": "gmx", "4": "hyperliquid"}[market["source"]]
        observed = latest.get(market["market_id"])
        reasons = []
        if observed:
            if observed["provider_age"]["state"] == "unavailable":
                reasons.append("provider_timestamp_absent")
            if "future" in (observed["provider_age"]["state"], observed["receive_age"]["state"]):
                reasons.append("evaluation_precedes_observation_time")
            last = price_responses.get(provider)
            if last and int(last["seq"]) > int(observed["capture"]["seq"]):
                reasons.append("later_price_response_without_this_market")
        cooldown = provider_views.get(provider, {}).get("cooldown", {}).get("state")
        if cooldown in ("deferred", "blocked_manual_review", "clock_regressed"):
            reasons.append("provider_cooldown_" + cooldown)
        state = observed["state"] if observed else "unavailable"
        if state == "recent_observation" and reasons:
            state = "incomplete"
        markets.append({"market_id": market["market_id"], "symbol": market["symbol"], "feed_id": market["feed_id"],
                        "launch_source": market["source"], "provider": provider, "state": state,
                        "reasons": reasons, "last_observation": observed})
    counts = Counter(m["state"] for m in markets)
    state = ("unavailable" if len(latest) == 0 else "stale" if counts["stale"] else
             "incomplete" if counts["unavailable"] or counts["incomplete"] or pending else "recent_observations")
    return {"state": state, "markets": markets, "market_state_counts": {k: str(v) for k, v in sorted(counts.items())},
            "launch_markets_observed": str(len(latest)), "launch_markets_expected": str(len(markets)),
            "providers": providers, "retained_gap_record_count": str(gap_records),
            "acquisition_error_count": str(acquisition_errors),
            "unfinished_request_count": str(len(pending)),
            "unfinished_requests": [provenance(r) for r in pending.values()],
            "issue_counts": {k: str(v) for k, v in sorted(issues.items())},
            "capture_kind_counts": {k: str(v) for k, v in sorted(kinds.items())},
            "diagnostics_complete_through_cutoff": True,
            "last_session_marker": None if last_session is None else {
                "kind": last_session["envelope"]["kind"], "recv_ns": last_session["envelope"]["recv_ns"],
                "capture": provenance(last_session)},
            "current_process_liveness": "unavailable", "continuous_coverage": "unknown",
            "between_poll_and_after_cutoff_coverage": "unknown"}


def cursor_decode(value):
    if not isinstance(value, str) or len(value) > 1024 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("invalid observation cursor")
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        result = strict_json(raw)
        if set(result) != {"format", "manifest_sha256", "as_of_ns", "max_age_ms", "after_seq"} or result["format"] != FORMAT:
            raise ValueError("cursor format")
        if not re.fullmatch(r"[0-9a-f]{64}", result["manifest_sha256"]):
            raise ValueError("cursor anchor")
        integer(result["as_of_ns"], "cursor time")
        integer(result["after_seq"], "cursor position", MAX_RECORDS)
        if not 1 <= integer(result["max_age_ms"], "cursor age", 86400000):
            raise ValueError("cursor age")
        return result
    except (ValueError, TypeError, KeyError):
        raise ValueError("invalid observation cursor") from None


def export_observations(directory, anchor, *, cursor=None, limit=5, as_of_ns=None, max_age_ms=None):
    """Return one bounded JSON page; every page verifies the full bounded prefix."""
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("observation page limit must be 1..20 captures")
    directory, anchor = safe_path(directory), safe_path(anchor)
    if directory == anchor or directory in anchor.parents:
        raise ValueError("anchor must be retained separately from archive")
    expected = limited(anchor, 100).decode("ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("separately retained SHA-256 required")
    decoded = cursor_decode(cursor) if cursor is not None else None
    if decoded and (decoded["manifest_sha256"] != expected or
                    as_of_ns is not None and as_of_ns != decoded["as_of_ns"] or
                    max_age_ms is not None and str(max_age_ms) != decoded["max_age_ms"]):
        raise ValueError("cursor anchor/time/freshness policy mismatch")
    as_of_ns = decoded["as_of_ns"] if decoded else str(time.time_ns()) if as_of_ns is None else as_of_ns
    max_age_ms = int(decoded["max_age_ms"]) if decoded else 60000 if max_age_ms is None else max_age_ms
    as_of = integer(as_of_ns, "evaluation time")
    if type(max_age_ms) is not int or not 1 <= max_age_ms <= 86400000:
        raise ValueError("max_age_ms must be 1..86400000")
    after = int(decoded["after_seq"]) if decoded else 0
    scratch_root = safe_path(ROOT / "data/observation-scratch")
    scratch_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="view-", dir=scratch_root) as tmp:
        manifest, cfg, records, input_bytes = staged(directory, expected, Path(tmp))
    if after > len(records):
        raise ValueError("cursor beyond fixed cutoff")
    threshold = max_age_ms * 10**6
    page = []
    for record in records[after:after + limit]:
        meta = record["envelope"]
        page.append({"capture": provenance(record), "kind": meta["kind"], "recv_ns": meta["recv_ns"],
                     "provider": meta.get("provider"), "route": meta.get("route"),
                     "http_status": meta.get("status"), "error": meta.get("error"),
                     "cooldown_decision": meta.get("cooldown_decision"),
                     "issues": record["normalization"]["issues"],
                     "observations": [observation(record, sample, as_of, threshold)
                                      for sample in record["normalization"]["samples"]]})
    end = after + len(page)
    next_cursor = None
    if end < len(records):
        payload = {"format": FORMAT, "manifest_sha256": expected, "as_of_ns": as_of_ns,
                   "max_age_ms": str(max_age_ms), "after_seq": str(end)}
        next_cursor = base64.urlsafe_b64encode(canonical(payload)).decode("ascii").rstrip("=")
    result = {"format": FORMAT,
              "scope": {"input_mode": "anchored_archive", "new_public_acquisition": False,
                        "recording_only": True, "valid_oracle_claim": False, "live_admission_claim": False,
                        "account_verdict": "unavailable", "chain_finality": "unverified",
                        "independent_equivalent_corroboration": "unavailable", "production_host_independence": "unverified"},
              "units": {"price_e18": "positive signed-i128-range integer string; USD per unit times 10^18",
                        "timestamps": "Unix nanoseconds as decimal strings; provider_time_ns may be null",
                        "source_ns": "provider time when present, otherwise local receive time; see timestamp_basis"},
              "cutoff": {**{k: manifest[k] for k in ("through", "config_sha256", "config_file_sha256", "captures_sha256",
                                                     "chain_tip_sha256", "normalizer_id", "evidence_class")},
                         "manifest_sha256": expected, "integrity": "verified", "deterministic_replay": "matched",
                         "anchor_trust": "caller_supplied_separate_hash; not a signature or external attestation"},
              "evaluation": {"as_of_ns": as_of_ns, "max_age_ms": str(max_age_ms),
                             "basis": "caller_time_or_local_wall_clock; not provider freshness attestation",
                             "cooldown_basis": "retained decision evaluated at wall clock; recorder monotonic gate remains authoritative"},
              "health": summarize(cfg, records, as_of, threshold),
              "page": {"after_seq": str(after), "through_seq": str(end), "capture_limit": str(limit),
                       "items": page, "has_more": next_cursor is not None, "next_cursor": next_cursor},
              "bounds": {"input_bytes": str(input_bytes), "max_input_bytes": str(MAX_INPUT_BYTES),
                         "max_records": str(MAX_RECORDS), "max_output_bytes": str(MAX_OUTPUT_BYTES),
                         "verification_timeout_seconds": str(VERIFY_TIMEOUT_SECONDS)}}
    if len(canonical(result)) + 1 > MAX_OUTPUT_BYTES:
        raise ValueError("observation output exceeds bound; request a smaller page")
    return result
