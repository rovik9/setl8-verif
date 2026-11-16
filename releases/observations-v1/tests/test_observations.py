"""Consumer contract regressions; synthetic histories never count as acquisition."""
import base64
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from verifier.archive import export_prefix
from verifier.config import ROOT, load
from verifier.observations import export_observations, MAX_RECORDS, MAX_INPUT_BYTES, MAX_OUTPUT_BYTES
from verifier.store import Store
from verifier.util import canonical, digest, strict_json

NOW = 1792959499000000000
ACTUAL = ROOT / "evidence/correction-2/actual-prefix"
ANCHOR = ROOT / "evidence/correction-2/anchors/actual-prefix.sha256"


class Observations(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "data/integration-test-scratch"
        scratch.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.root = Path(self.tmp.name)
        self.cfg = load(ROOT / "config/correction-2.json") | {
            "data_dir": str(self.root / "db"), "evidence_class": "fixture", "min_free_bytes": 0}
        self.store = Store(self.cfg)
        self.counter = 0

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def response(self, body, provider="hyperliquid", route="xyz_contexts", *, status=200, error=None, headers=b"", recv=NOW):
        self.counter += 1
        request = "synthetic-" + str(self.counter)
        self.store.append("start-" + request, {"kind": "request_started", "request_id": request, "recv_ns": str(recv)})
        self.store.append(request, {"kind": "response", "request_id": request, "provider": provider, "route": route,
                                    "recv_ns": str(recv), "status": status, "error": error}, body, headers)
        self.store.drain()

    def hl(self, missing=False):
        names = [m["symbol"] for m in self.cfg["catalog"]["markets"] if m["source"] == "4"]
        if missing:
            names = names[:-1]
        return canonical([{"universe": [{"name": n} for n in names]}, [{"oraclePx": "123.000000000000000001"} for _ in names]])

    def gmx(self):
        address = "0x" + "a" * 40
        self.response(canonical({"tokens": [{"symbol": "BTC", "address": address, "decimals": 18}]}), "gmx", "tokens")
        self.response(canonical([{"tokenSymbol": "BTC", "tokenAddress": address, "minPrice": "1000000000000",
                                  "maxPrice": "1000000000001", "updatedAt": NOW // 10**6}]), "gmx", "tickers")

    def archive(self, name="prefix"):
        path, anchor = self.root / name, self.root / (name + ".sha256")
        export_prefix(self.store, path, anchor)
        return path, anchor

    def view(self, source=None, **kwargs):
        source = source or self.archive()
        return export_observations(*source, as_of_ns=kwargs.pop("as_of_ns", str(NOW)), **kwargs)

    def test_retained_actual_prices_identities_metadata_and_hash_provenance(self):
        raw = (ACTUAL / "captures.jsonl").read_bytes().splitlines(keepends=True)
        records = [strict_json(line) for line in raw]
        when = str(max(int(r["envelope"]["recv_ns"]) for r in records))
        view = self.view((ACTUAL, ANCHOR), limit=20, as_of_ns=when)
        expected = {s["market_id"]: (r, s) for r in records for s in r["normalization"]["samples"]}
        self.assertEqual(view["cutoff"]["manifest_sha256"], ANCHOR.read_text().strip())
        self.assertEqual(view["cutoff"]["evidence_class"], "actual_public_acquisition")
        self.assertEqual(view["health"]["launch_markets_observed"], "21")
        self.assertEqual(view["health"]["unfinished_request_count"], "0")
        self.assertEqual(view["health"]["last_session_marker"]["kind"], "session_end")
        for market in view["health"]["markets"]:
            record, sample = expected[market["market_id"]]
            actual = market["last_observation"]
            self.assertEqual(actual["sample"], sample)
            self.assertEqual(actual["capture"]["record_sha256"], digest(raw[int(record["seq"])-1]))
            for field in ("body_sha256", "headers_sha256", "chain_sha256", "normalization_sha256"):
                self.assertEqual(actual["capture"][field], record[field])
            if market["provider"] == "gmx":
                self.assertEqual(sample["metadata_ref"]["capture_seq"], "3")
                self.assertEqual(sample["metadata_ref"]["body_sha256"], records[2]["body_sha256"])
            else:
                self.assertIsNone(sample["provider_time_ns"])
                self.assertEqual(actual["provider_age"]["state"], "unavailable")
                self.assertIn("provider_timestamp_absent", market["reasons"])
        self.assertEqual(sum(len(i["observations"]) for i in view["page"]["items"]), 21)
        self.assertFalse(view["scope"]["valid_oracle_claim"])
        self.assertFalse(view["scope"]["live_admission_claim"])

    def test_controlled_fresh_stale_future_and_absent_provider_time(self):
        self.gmx(); self.response(self.hl())
        source = self.archive()
        fresh = self.view(source, as_of_ns=str(NOW + 10**9), max_age_ms=1000)
        btc, hl = fresh["health"]["markets"][0], fresh["health"]["markets"][9]
        self.assertEqual(btc["state"], "recent_observation")
        self.assertEqual(btc["last_observation"]["sample"]["price_e18"], "1000000000000500000")
        self.assertEqual(hl["state"], "incomplete")
        self.assertEqual(hl["last_observation"]["sample"]["price_e18"], "123000000000000000001")
        self.assertEqual(hl["last_observation"]["sample"]["source_ns"], str(NOW))
        stale = self.view(source, as_of_ns=str(NOW + 10**9 + 1), max_age_ms=1000)
        self.assertEqual(stale["health"]["markets"][0]["state"], "stale")
        self.assertEqual(stale["health"]["markets"][9]["state"], "stale")
        future = self.view(source, as_of_ns=str(NOW - 1))
        self.assertEqual(future["health"]["markets"][0]["state"], "incomplete")
        self.assertEqual(future["health"]["markets"][0]["last_observation"]["receive_age"]["age_ns"], "-1")

    def test_paging_keeps_cutoff_and_time_when_store_grows(self):
        self.response(self.hl())
        source = self.archive()
        page1 = self.view(source, limit=1)
        self.response(self.hl(), recv=NOW + 1)
        newer = self.archive("newer")
        with patch("verifier.observations.time.time_ns", return_value=NOW + 10**15):
            page2 = export_observations(*source, cursor=page1["page"]["next_cursor"], limit=1)
        self.assertEqual(page1["health"], page2["health"])
        self.assertEqual(page1["evaluation"], page2["evaluation"])
        self.assertEqual(page2["cutoff"]["through"], "2")
        self.assertEqual([i["capture"]["seq"] for i in page1["page"]["items"] + page2["page"]["items"]], ["1", "2"])
        self.assertFalse(page2["page"]["has_more"])
        with self.assertRaisesRegex(ValueError, "cursor anchor"):
            export_observations(*newer, cursor=page1["page"]["next_cursor"])

    def test_later_failures_missing_markets_and_pending_requests_are_explicit(self):
        self.response(self.hl())
        self.response(self.hl(missing=True), recv=NOW + 1)
        self.response(b"", status=None, error="curl_exit_28", recv=NOW + 2)
        self.store.append("pending", {"kind": "request_started", "request_id": "pending", "recv_ns": str(NOW + 3)})
        self.store.drain()
        view = self.view(as_of_ns=str(NOW + 3))
        health = view["health"]
        self.assertEqual(health["acquisition_error_count"], "1")
        self.assertEqual(health["unfinished_request_count"], "1")
        self.assertEqual(health["unfinished_requests"][0]["seq"], "7")
        self.assertEqual(health["retained_gap_record_count"], "2")
        self.assertEqual(health["launch_markets_observed"], "12")
        self.assertIn("later_price_response_without_this_market", health["markets"][20]["reasons"])
        hl = next(p for p in health["providers"] if p["provider"] == "hyperliquid")
        self.assertEqual(hl["last_launch_price_success"]["capture"]["seq"], "4")
        self.assertEqual(hl["last_response"]["error"], "curl_exit_28")
        self.assertEqual(hl["last_http_success"]["capture"]["seq"], "4")
        self.assertEqual(health["continuous_coverage"], "unknown")

    def test_provider_wide_cooldown_raw_decision_provenance_and_expiry(self):
        self.gmx()
        self.response(b"rate limited", "gmx", "tokens", status=429, headers=b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 3600\r\n\r\n")
        # An archived later success must not clear or shorten a prior cooldown.
        self.response(b"{}", "gmx", "tokens", recv=NOW + 1)
        source = self.archive()
        view = self.view(source)
        gmx = view["health"]["providers"][0]
        cooldown = gmx["cooldown"]
        self.assertEqual(cooldown["state"], "deferred")
        self.assertEqual(cooldown["decision"]["scope"], "provider")
        self.assertEqual(cooldown["capture"]["seq"], "6")
        self.assertEqual(cooldown["decision"]["raw_values"][0]["preview"].strip(), "3600")
        self.assertIn("provider_cooldown_deferred", view["health"]["markets"][0]["reasons"])
        elapsed = self.view(source, as_of_ns=str(NOW + 3600*10**9))
        self.assertEqual(elapsed["health"]["providers"][0]["cooldown"]["state"], "elapsed_by_wall_clock")
        regressed = self.view(source, as_of_ns=str(NOW - 1))
        self.assertEqual(regressed["health"]["providers"][0]["cooldown"]["state"], "clock_regressed")

    def test_unsafe_cooldown_remains_manual_review(self):
        self.response(b"", status=429, headers=b"HTTP/1.1 429 Throttled\r\nRetry-After: nonsense\r\n\r\n")
        self.response(b"", status=429, headers=b"HTTP/1.1 429 Throttled\r\nRetry-After: 1\r\n\r\n")
        view = self.view(as_of_ns=str(NOW + 86400*10**9))
        cooldown = view["health"]["providers"][1]["cooldown"]
        self.assertEqual(cooldown["state"], "blocked_manual_review")
        self.assertEqual(cooldown["capture"]["seq"], "2")

    def test_context_prices_do_not_fill_launch_coverage(self):
        body = canonical({"error": [], "result": {p: {"c": ["100"]} for p in ("XXBTZUSD", "XETHZUSD", "SOLUSD")}})
        self.response(body, "kraken_context", "spot_ticker")
        view = self.view(limit=20)
        self.assertEqual(view["health"]["state"], "unavailable")
        self.assertEqual(view["health"]["launch_markets_observed"], "0")
        self.assertTrue(all(m["last_observation"] is None for m in view["health"]["markets"]))
        observations = view["page"]["items"][1]["observations"]
        self.assertEqual(len(observations), 3)
        self.assertTrue(all("contextual only" in o["sample"]["price_meaning"] for o in observations))

    def test_cursor_and_parameter_rejections(self):
        self.response(self.hl()); source = self.archive()
        token = self.view(source, limit=1)["page"]["next_cursor"]
        for kwargs in ({"limit": 0}, {"limit": 21}, {"limit": True}, {"as_of_ns": "01"}, {"as_of_ns": str(2**63)},
                       {"as_of_ns": NOW}, {"max_age_ms": 0}, {"max_age_ms": True}, {"max_age_ms": 86400001},
                       {"cursor": "bad!"}, {"cursor": "a"*1025}, {"cursor": token, "max_age_ms": 1},
                       {"cursor": token, "as_of_ns": str(NOW + 1)}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.view(source, **kwargs)
        decoded = strict_json(base64.urlsafe_b64decode(token + "=" * (-len(token)%4)))
        for key, bad in (("after_seq", "3"), ("as_of_ns", None), ("max_age_ms", "0"), ("format", "future-v2")):
            damaged = decoded | {key: bad}
            token2 = base64.urlsafe_b64encode(canonical(damaged)).decode().rstrip("=")
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.view(source, cursor=token2)

    def test_raw_normalization_and_anchor_corruption_fail_closed(self):
        self.response(self.hl()); source = self.archive()
        for mutation in ("blob", "normalization", "anchor"):
            copy = self.root / mutation; shutil.copytree(source[0], copy)
            anchor = self.root / (mutation + ".sha256"); anchor.write_bytes(source[1].read_bytes())
            if mutation == "blob":
                target = next(p for p in (copy / "blobs").iterdir() if p.stat().st_size)
                target.write_bytes(b"corrupt")
            elif mutation == "normalization":
                records = [strict_json(x) for x in (copy / "captures.jsonl").read_bytes().splitlines()]
                records[1]["normalization"]["samples"][0]["price_e18"] = "1"
                records[1]["normalization_sha256"] = digest(canonical(records[1]["normalization"]))
                raw = b"".join(canonical(r)+b"\n" for r in records)
                (copy / "captures.jsonl").write_bytes(raw)
                manifest = strict_json((copy / "manifest.json").read_bytes()) | {"captures_sha256": digest(raw)}
                (copy / "manifest.json").write_bytes(canonical(manifest))
                anchor.write_text(digest(canonical(manifest)) + "\n")
            else:
                anchor.write_text("0"*64 + "\n")
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.view((copy, anchor))

    def test_staging_uses_verified_snapshot_if_source_changes_during_verification(self):
        self.response(self.hl()); source = self.archive()
        real = subprocess.run
        def mutate_after_verification(*args, **kwargs):
            result = real(*args, **kwargs)
            (source[0] / "captures.jsonl").write_bytes(b"changed after staging")
            return result
        with patch("verifier.observations.subprocess.run", side_effect=mutate_after_verification):
            view = self.view(source)
        self.assertEqual(view["health"]["launch_markets_observed"], "12")
        self.assertEqual(view["cutoff"]["integrity"], "verified")

    def test_record_byte_output_and_verification_time_bounds(self):
        self.response(self.hl()); source = self.archive()
        # Refuse oversized cutoff before spawning a verifier.
        manifest = strict_json((source[0] / "manifest.json").read_bytes()) | {"through": str(MAX_RECORDS + 1)}
        (source[0] / "manifest.json").write_bytes(canonical(manifest))
        source[1].write_text(digest(canonical(manifest)) + "\n")
        with patch("verifier.observations.subprocess.run") as run, self.assertRaises(ValueError):
            self.view(source)
        run.assert_not_called()
        source = self.archive("normal")
        with patch("verifier.observations.MAX_INPUT_BYTES", 100), self.assertRaisesRegex(ValueError, "byte bound"):
            self.view(source)
        with patch("verifier.observations.MAX_OUTPUT_BYTES", 100), self.assertRaisesRegex(ValueError, "output exceeds"):
            self.view(source)
        with patch("verifier.observations.subprocess.run", side_effect=subprocess.TimeoutExpired("verify", 15)), self.assertRaisesRegex(ValueError, "time budget"):
            self.view(source)
        view = self.view(source)
        self.assertLessEqual(int(view["bounds"]["input_bytes"]), MAX_INPUT_BYTES)
        self.assertLessEqual(len(canonical(view))+1, MAX_OUTPUT_BYTES)
        self.assertEqual(list((ROOT / "data/observation-scratch").iterdir()), [])

    def test_read_only_input_and_cli_do_not_require_config_or_store(self):
        self.response(self.hl()); source = self.archive()
        files = [p for p in source[0].rglob("*") if p.is_file()] + [source[1]]
        before = {str(p): digest(p.read_bytes()) for p in files}
        result = subprocess.run([sys.executable, "-m", "verifier", "--config", "/unavailable/config.json", "observations",
                                 str(source[0]), "--anchor", str(source[1]), "--as-of-ns", str(NOW), "--limit", "1"],
                                cwd=ROOT, capture_output=True, text=True, check=True)
        view = json.loads(result.stdout)
        self.assertEqual(view["cutoff"]["evidence_class"], "fixture")
        self.assertEqual(view["format"], "setl8-verifier-observations-v1")
        self.assertEqual(before, {str(p): digest(p.read_bytes()) for p in files})
        self.assertLessEqual(len(result.stdout.encode()), MAX_OUTPUT_BYTES)
        self.assertEqual(view["health"]["current_process_liveness"], "unavailable")
        self.assertEqual(view["scope"]["account_verdict"], "unavailable")

    def test_symlinks_extra_files_and_internal_anchors_are_refused(self):
        self.response(self.hl()); source = self.archive()
        internal = source[0] / "anchor.sha256"
        internal.write_bytes(source[1].read_bytes())
        with self.assertRaisesRegex(ValueError, "separately"):
            self.view((source[0], internal))
        with self.assertRaises(ValueError):
            self.view(source)
        internal.unlink()
        link = self.root / "link"; link.symlink_to(source[0], target_is_directory=True)
        with self.assertRaises(ValueError):
            self.view((link, source[1]))

    def test_published_schema_matches_actual_and_negative_fixture_views(self):
        # Check the subset used by our published schema without making a
        # third-party schema library a requirement of the offline test gate.
        schema = strict_json((ROOT / "schemas/observations-v1.schema.json").read_bytes())
        def valid(value, rule):
            if "$ref" in rule:
                return valid(value, schema["$defs"][rule["$ref"].split("/")[-1]])
            if "anyOf" in rule:
                return any(valid(value, choice) for choice in rule["anyOf"])
            if "const" in rule and value != rule["const"]:
                return False
            if "enum" in rule and value not in rule["enum"]:
                return False
            kind = rule.get("type")
            if kind == "null": return value is None
            if kind == "boolean": return type(value) is bool
            if kind == "integer":
                return type(value) is int and rule.get("minimum", value) <= value <= rule.get("maximum", value)
            if kind == "string":
                return (type(value) is str and len(value) <= rule.get("maxLength", len(value)) and
                        ("pattern" not in rule or re.fullmatch(rule["pattern"], value) is not None))
            if kind == "array":
                return type(value) is list and len(value) <= rule.get("maxItems", len(value)) and all(valid(v, rule["items"]) for v in value)
            if kind == "object":
                if type(value) is not dict or not set(rule.get("required", ())) <= value.keys(): return False
                properties = rule.get("properties", {})
                extra = rule.get("additionalProperties", True)
                for key, item in value.items():
                    if key in properties:
                        if not valid(item, properties[key]): return False
                    elif extra is False or isinstance(extra, dict) and not valid(item, extra): return False
            return True
        self.response(self.hl())
        self.response(b"", status=429, headers=b"HTTP/1.1 429 Throttled\r\nRetry-After: unsafe\r\n\r\n")
        fixture = self.view(limit=20)
        actual = self.view((ACTUAL, ANCHOR), limit=20)
        for view in (fixture, actual):
            self.assertTrue(valid(view, schema))
            broken = strict_json(canonical(view))
            broken["cutoff"]["manifest_sha256"] = "wrong hash"
            self.assertFalse(valid(broken, schema))
            broken = strict_json(canonical(view))
            market = next(m for m in broken["health"]["markets"] if m["last_observation"])
            market["last_observation"]["sample"]["price_e18"] = 1.25
            self.assertFalse(valid(broken, schema))


if __name__ == "__main__":
    unittest.main()
