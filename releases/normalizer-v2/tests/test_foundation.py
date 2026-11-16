import base64
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from verifier.archive import export_prefix, verify_prefix
from verifier.config import load, ROOT, identity
from verifier.normalize import decimal_e18, normalize
from verifier.service import health, recover, retry_delay, run
from verifier.store import Store
from verifier.transport import fetch, ROUTES
from verifier.util import canonical, digest, strict_json

NOW = 1792850000123
ADDR = "0x" + "a" * 40


class Foundation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="setl8-verifier-fixture-", dir=Path(tempfile.gettempdir()).resolve())
        self.cfg = load(ROOT / "config/correction-1.json") | {"data_dir": str(Path(self.tmp.name)/"db"), "evidence_class": "fixture", "min_free_bytes": 0, "request_timeout_ms":8000, "connect_timeout_ms":3000, "max_attempts":2}
        self.store = Store(self.cfg)
        self.counter = 0

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def meta(self, provider="hyperliquid", route="xyz_contexts", **extra):
        return {"kind": "response", "provider": provider, "route": route, "status": 200, "error": None,
                "recv_ns": str(NOW*10**6 + self.counter), "start_ns": str(NOW*10**6), **extra}

    def response(self, body, provider="hyperliquid", route="xyz_contexts", **extra):
        self.counter += 1
        request_id = "req-" + str(self.counter)
        self.store.append("start-" + request_id, {"kind":"request_started", "request_id":request_id, "recv_ns":str(NOW*10**6)})
        return self.store.append(request_id, self.meta(provider,route,request_id=request_id,**extra), body)

    def hl(self, price="123.456", **extra):
        names = [m["symbol"] for m in self.cfg["catalog"]["markets"] if m["source"] == "4"]
        return canonical([{"universe":[{"name":name} for name in names]}, [{"oraclePx":price, **extra} for _ in names]])

    def gmx(self, ts=NOW, low="1000000000000", high="1000000000001", decimals=18):
        self.response(canonical([{"symbol":"BTC", "address":ADDR,"decimals":decimals}]),"gmx","tokens")
        self.response(canonical([{"tokenSymbol":"BTC", "tokenAddress":ADDR,"minPrice":low,"maxPrice":high,"updatedAt":ts,"timestamp":NOW//1000}]),"gmx","tickers")
        self.store.drain()
        return strict_json(self.store.db.execute("SELECT value FROM results ORDER BY seq DESC LIMIT 1").fetchone()[0])

    def archive(self):
        self.response(self.hl())
        self.response(b'{broken')
        self.store.drain()
        dest, anchor = Path(self.tmp.name)/"archive", Path(self.tmp.name)/"anchors/manifest.sha256"
        info = export_prefix(self.store,dest,anchor)
        return dest,anchor,info

    def test_exact_decimal_and_i128_bounds(self):
        self.assertEqual(decimal_e18("1.000000000000000001"), 10**18+1)
        for bad in (1.2, 1, True, "1e3", "-1", "0", "NaN", "1.0000000000000000001", str(2**127)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decimal_e18(bad)

    def test_gmx_midpoint_floor_scaling_and_timestamp_semantics(self):
        r = self.gmx()
        s = r["samples"][0]
        self.assertEqual(s["price_e18"], "1000000000000500000")
        self.assertEqual(s["provider_time_ns"], str(NOW*10**6))
        self.assertEqual(s["instrument"], "gmx:arbitrum:"+ADDR)
        self.assertIsNotNone(s["metadata_ref"])
        self.assertTrue(any(x["code"] == "market_parse_failure" for x in r["issues"]))

    def test_gmx_rejects_seconds_or_missing_updatedAt(self):
        r = self.gmx(ts=NOW//1000)
        self.assertEqual(r["samples"],[])
        self.assertTrue(any(x["code"] == "missing_or_invalid_provider_timestamp" for x in r["issues"]))

    def test_gmx_token_address_mismatch(self):
        self.response(canonical([{"symbol":"BTC","address":ADDR,"decimals":18}]),"gmx","tokens")
        self.response(canonical([{"tokenSymbol":"BTC","tokenAddress":"0x"+"b"*40,"minPrice":"1","maxPrice":"1","updatedAt":NOW}]),"gmx","tickers")
        self.store.drain()
        r = strict_json(self.store.db.execute("SELECT value FROM results ORDER BY seq DESC LIMIT 1").fetchone()[0])
        self.assertEqual(r["samples"],[])

    def test_no_hl_mark_mid_or_wrong_instrument_fallback(self):
        data = strict_json(self.hl())
        for ctx in data[1]:
            del ctx["oraclePx"]
            ctx.update(markPx="999",midPx="888")
        r,_ = normalize(self.meta(),canonical(data),self.cfg,None)
        self.assertEqual(r["samples"],[])
        data = strict_json(self.hl())
        data[0]["universe"][0]["name"] = "JP225"
        r,_ = normalize(self.meta(),canonical(data),self.cfg,None)
        self.assertEqual(len(r["samples"]),11)

    def test_missing_provider_time_remains_null_and_new_receipt_not_duplicate(self):
        self.response(self.hl())
        self.response(self.hl())
        self.store.drain()
        r = strict_json(self.store.db.execute("SELECT value FROM results ORDER BY seq DESC LIMIT 1").fetchone()[0])
        self.assertEqual(len(r["samples"]),12)
        self.assertTrue(all(s["provider_time_ns"] is None and s["duplicate_of_capture_seq"] is None for s in r["samples"]))
        self.assertEqual(sum(x["code"]=="missing_provider_timestamp" for x in r["issues"]),12)

    def test_semantic_duplicates_conflicts_and_regressions(self):
        self.gmx()
        body = lambda ts, val: canonical([{"tokenSymbol":"BTC","tokenAddress":ADDR,"minPrice":val,"maxPrice":val,"updatedAt":ts}])
        for ts,val in ((NOW,"2000000000000"),(NOW,"2000000000000"),(NOW-1,"3000000000000")):
            self.response(body(ts,val),"gmx","tickers")
        self.store.drain()
        issues = [x["code"] for r in self.store.db.execute("SELECT value FROM results") for x in strict_json(r[0])["issues"]]
        for code in ("semantic_duplicate","same_timestamp_price_conflict","source_time_regression"):
            self.assertIn(code,issues)

    def test_malformed_raw_bytes_and_duplicate_keys_survive(self):
        for body in (b'\xff\x00{broken', b'{"a":1,"a":2}', b'{"a":NaN}'):
            seq,_ = self.response(body)
            self.store.drain()
            self.assertEqual(self.store.get(seq)["body"],body)
            r = strict_json(self.store.db.execute("SELECT value FROM results WHERE seq=?",(seq,)).fetchone()[0])
            self.assertEqual(r["samples"],[])
            self.assertEqual(r["issues"][0]["code"],"malformed_response")

    def test_raw_idempotency_conflict_and_commit_before_ack(self):
        meta = {"kind":"test_gap","recv_ns":"1"}
        receipt = self.store.append("same",meta,b"\x00\xff")
        other = sqlite3.connect(self.store.path)
        self.assertEqual(other.execute("SELECT body FROM captures WHERE seq=?",(receipt[0],)).fetchone()[0],b"\x00\xff")
        other.close()
        self.assertEqual(self.store.append("same",meta,b"\x00\xff"),receipt)
        with self.assertRaises(ValueError):
            self.store.append("same",meta,b"changed")
        self.store.db.execute("CREATE TRIGGER fail_capture BEFORE INSERT ON captures BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.append("no-ack",meta,b"new")
        self.assertEqual(self.store.tip(),1)

    def test_normalization_transaction_rolls_back_with_cursor(self):
        self.response(self.hl())
        self.store.drain(1)
        self.store.db.execute("CREATE TRIGGER fail_result BEFORE INSERT ON results BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.normalize_one()
        self.assertEqual(self.store.cursor(),1)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0],0)
        self.store.db.execute("DROP TRIGGER fail_result")
        self.store.drain()
        self.assertEqual(self.store.cursor(),2)

    def test_subprocess_crash_after_commit_and_pending_recovery(self):
        code = '''import json,os,sys
from verifier.store import Store
c=json.loads(sys.stdin.read());s=Store(c)
s.append('crash-start',{'kind':'request_started','request_id':'crash','recv_ns':'1'})
os._exit(9)
'''
        child = subprocess.run([sys.executable,"-c",code],input=json.dumps(self.cfg),text=True,cwd=ROOT,timeout=5)
        self.assertEqual(child.returncode,9)
        self.assertEqual(self.store.tip(),1)
        with self.store.writer():
            recover(self.store)
        self.assertEqual(self.store.cursor(),2)
        self.assertEqual(strict_json(self.store.get(2)["envelope"])["kind"],"request_interrupted")
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM requests WHERE completed_seq IS NULL").fetchone()[0],0)

    def test_subprocess_uncommitted_write_rolls_back(self):
        code = '''import json,os,sys
from verifier.store import Store
s=Store(json.loads(sys.stdin.read()));s.db.execute('BEGIN IMMEDIATE')
s.db.execute("INSERT INTO runs VALUES('not-committed','running','1',NULL,'fixture')")
os._exit(8)
'''
        child = subprocess.run([sys.executable,"-c",code],input=json.dumps(self.cfg),text=True,cwd=ROOT,timeout=5)
        self.assertEqual(child.returncode,8)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0],0)

    def test_writer_lock_busy_database_and_storage_reserve(self):
        with self.store.writer(), self.assertRaises(ValueError):
            with self.store.writer():
                pass
        other = sqlite3.connect(self.store.path)
        other.execute("BEGIN IMMEDIATE")
        started = time.monotonic()
        with self.assertRaises(sqlite3.OperationalError):
            self.store.append("locked",{"kind":"gap","recv_ns":"1"})
        self.assertLess(time.monotonic()-started,3)
        other.rollback();other.close()
        with patch("verifier.store.shutil.disk_usage",return_value=shutil._ntuple_diskusage(100,100,0)), self.assertRaises(OSError):
            self.store.capacity()

    def test_archive_anchor_replay_fixed_prefix_and_no_overwrite(self):
        dest,anchor,info = self.archive()
        self.response(self.hl("789"));self.store.drain()
        verified = verify_prefix(dest,anchor.read_text().strip())
        self.assertEqual(verified["through"],info["through"])
        self.assertEqual(verified["deterministic_replay"],"matched")
        with self.assertRaises(ValueError):
            export_prefix(self.store,dest,anchor)
        with self.assertRaises(ValueError):
            verify_prefix(dest,"f"*64)

    def test_archive_rejects_body_corruption(self):
        dest,anchor,_ = self.archive()
        blob = next(p for p in (dest/"blobs").iterdir() if p.stat().st_size)
        blob.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            verify_prefix(dest,anchor.read_text().strip())

    def test_archive_rejects_modified_normalization_even_with_new_internal_hashes(self):
        dest,anchor,_ = self.archive()
        lines = (dest/"captures.jsonl").read_bytes().splitlines()
        r = strict_json(lines[1]);r["normalization"]["samples"][0]["price_e18"] = "1"
        r["normalization_sha256"] = digest(canonical(r["normalization"]))
        lines[1] = canonical(r)
        encoded = b"\n".join(lines)+b"\n";(dest/"captures.jsonl").write_bytes(encoded)
        m = strict_json((dest/"manifest.json").read_bytes());m["captures_sha256"] = digest(encoded)
        mb = canonical(m);(dest/"manifest.json").write_bytes(mb)
        with self.assertRaisesRegex(ValueError,"normalization mismatch"):
            verify_prefix(dest,digest(mb))

    def test_archive_sequence_truncation_extra_files_and_symlink_rejected(self):
        dest,anchor,_ = self.archive()
        (dest/"surprise").write_text("x")
        with self.assertRaises(ValueError):
            verify_prefix(dest,anchor.read_text().strip())
        (dest/"surprise").unlink()
        blob = next((dest/"blobs").iterdir());original=blob.read_bytes();blob.unlink()
        elsewhere = Path(self.tmp.name)/"elsewhere";elsewhere.write_bytes(original);blob.symlink_to(elsewhere)
        with self.assertRaises(ValueError):
            verify_prefix(dest,anchor.read_text().strip())

    def test_readonly_health_and_no_authority_configuration(self):
        self.response(self.hl());self.store.drain()
        ro = Store(self.cfg,readonly=True)
        try:
            h = health(ro,1)
            self.assertEqual(h["account_verdict"],"unavailable")
            self.assertFalse(h["trading_ready"])
            self.assertTrue(h["diagnostics_truncated"])
            with self.assertRaises(sqlite3.OperationalError):
                ro.db.execute("DELETE FROM runs")
        finally:
            ro.close()
        bad = Path(self.tmp.name)/"bad.json"
        for change in ({"database_url":"postgresql://127.0.0.1:55438/x"},{"private_key":"fixture"},{"data_dir":"/Users/rovik/Documents/setl8-back/.local/nope"}):
            bad.write_text(json.dumps(change))
            with self.assertRaises(ValueError):
                load(bad)
        self.assertEqual(set(ROUTES),{"gmx","hyperliquid","kraken_context"})
        for routes in ROUTES.values():
            self.assertTrue(all(r[1]=="GET" or r[2]=="https://api.hyperliquid.xyz/info" for r in routes))

    def test_configuration_identity_is_immutable(self):
        with self.assertRaises(ValueError):
            Store(self.cfg | {"interval_ms":6000})

    def test_raw_response_survives_process_crash_before_normalization(self):
        code='''import json,os,sys
from verifier.store import Store
p=json.loads(sys.stdin.read());s=Store(p['cfg'])
s.append('start-complete',{'kind':'request_started','request_id':'complete','recv_ns':'1'})
s.append('complete',p['meta'],p['body'].encode())
os._exit(7)
'''
        payload={"cfg":self.cfg,"meta":self.meta(request_id="complete"),"body":self.hl().decode()}
        child=subprocess.run([sys.executable,"-c",code],input=json.dumps(payload),text=True,cwd=ROOT,timeout=5)
        self.assertEqual(child.returncode,7)
        self.assertEqual(self.store.tip(),2);self.assertEqual(self.store.cursor(),0)
        recover(self.store)
        self.assertEqual(self.store.tip(),2);self.assertEqual(self.store.cursor(),2)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0],12)

    def test_raw_envelope_corruption_and_immutable_triggers(self):
        self.response(self.hl());self.store.drain()
        for table in ("settings","captures","results","samples"):
            with self.subTest(table=table), self.assertRaises(sqlite3.IntegrityError):
                self.store.db.execute("DELETE FROM "+table)
        self.store.db.execute("DROP TRIGGER immutable_captures_UPDATE")
        self.store.db.execute("UPDATE captures SET envelope=? WHERE seq=2",(b'{}',));self.store.db.commit()
        with self.assertRaisesRegex(ValueError,"chain integrity"):
            self.store.get(2)

    def test_capture_body_quota_backpressure_and_second_writer(self):
        with self.assertRaises(ValueError):
            self.store.append("oversize",{"kind":"gap"},b"x"*(self.cfg["max_body_bytes"]+1))
        with patch.object(self.store,"tip",return_value=self.cfg["max_captures"]), self.assertRaises(OSError):
            self.store.capacity()
        with self.store.writer(), self.assertRaises(ValueError):
            run(self.cfg,1,cycles=1,acquire=lambda *_:None)

    def test_archive_rejects_truncated_or_reordered_fixed_prefix(self):
        dest,anchor,_=self.archive()
        original=(dest/"captures.jsonl").read_bytes()
        lines=original.splitlines(keepends=True)
        for encoded in (b"".join(lines[:-1]),lines[1]+lines[0]+b"".join(lines[2:])):
            (dest/"captures.jsonl").write_bytes(encoded)
            with self.assertRaises(ValueError):
                verify_prefix(dest,anchor.read_text().strip())

    def test_export_requires_normalized_prefix_and_separate_anchor(self):
        self.response(self.hl())
        dest=Path(self.tmp.name)/"not-normalized"
        with self.assertRaises(ValueError):
            export_prefix(self.store,dest,Path(self.tmp.name)/"anchor")
        self.store.drain()
        with self.assertRaises(ValueError):
            export_prefix(self.store,dest,dest/"embedded-anchor")

    def test_retry_bounds_and_no_backend_prices(self):
        self.assertEqual(retry_delay(self.cfg,3),8)
        self.assertLessEqual(retry_delay(self.cfg,10),10)
        self.assertEqual(retry_delay(self.cfg,0),1)
        for provider in ROUTES:
            for _,_,url,_ in ROUTES[provider]:
                self.assertNotIn("127.0.0.1",url)
                self.assertNotIn("55438",url)


class Network(unittest.TestCase):
    setUp = Foundation.setUp
    tearDown = Foundation.tearDown
    meta = Foundation.meta
    response = Foundation.response
    hl = Foundation.hl

    def server(self, status=200, body=None, delay=0, partial=False, headers=None, raw_response=None):
        body = self.hl() if body is None else body
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def do_POST(inner):
                inner.rfile.read(int(inner.headers.get("Content-Length",0)))
                if raw_response is not None:
                    inner.wfile.write(raw_response);inner.wfile.flush();inner.close_connection=True
                    return
                inner.send_response(status)
                inner.send_header("Content-Length",str(len(body)))
                inner.send_header("Connection","close")
                for k,v in (headers or {}).items():
                    inner.send_header(k,v)
                inner.end_headers()
                try:
                    if partial:
                        inner.wfile.write(body[:7]);inner.wfile.flush()
                    time.sleep(delay)
                    inner.wfile.write(body[7:] if partial else body)
                except (BrokenPipeError,ConnectionResetError):
                    pass
            def log_message(inner,*args):
                pass
        # Avoid the standard test server's unbounded reverse-DNS lookup on macOS.
        with patch("http.server.socket.getfqdn", return_value="localhost"):
            server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        server.daemon_threads=True
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        return "http://127.0.0.1:"+str(server.server_port)+"/fixture"

    def test_network_timeout_preserves_partial_response(self):
        url=self.server(delay=.5,partial=True)
        cfg=self.cfg|{"request_timeout_ms":100,"connect_timeout_ms":100}
        started=time.monotonic()
        meta,body,headers=fetch(ROUTES["hyperliquid"][0],cfg,threading.Event(),fixture_url=url)
        self.assertLess(time.monotonic()-started,1)
        self.assertIsNotNone(meta["error"])
        self.assertEqual(body,self.hl()[:7]);self.assertIn(b"HTTP/1.1 200",headers)
        self.response(body,error=meta["error"]);self.store.drain()
        r=strict_json(self.store.db.execute("SELECT value FROM results ORDER BY seq DESC LIMIT 1").fetchone()[0])
        self.assertEqual(r["samples"],[])

    def test_network_body_limit_and_redirect_no_follow(self):
        url=self.server(body=b"x"*300000)
        meta,body,_=fetch(ROUTES["hyperliquid"][0],self.cfg|{"max_body_bytes":256},threading.Event(),fixture_url=url)
        self.assertEqual(meta["error"],"response_size_limit");self.assertEqual(len(body),256)
        url=self.server(status=302,body=b"move",headers={"Location":"http://127.0.0.1:1/forbidden"})
        meta,body,_=fetch(ROUTES["hyperliquid"][0],self.cfg,threading.Event(),fixture_url=url)
        self.assertEqual(meta["status"],302);self.assertEqual(body,b"move")

    def test_network_exact_limit_is_complete_and_unavailable_is_bounded(self):
        url=self.server(body=b"x"*256)
        cfg=self.cfg|{"max_body_bytes":256,"request_timeout_ms":200,"connect_timeout_ms":100}
        meta,body,headers=fetch(ROUTES["hyperliquid"][0],cfg,threading.Event(),fixture_url=url)
        self.assertIsNone(meta["error"]);self.assertEqual(body,b"x"*256)
        started=time.monotonic()
        meta,body,_=fetch(ROUTES["hyperliquid"][0],cfg,threading.Event(),fixture_url="http://127.0.0.1:1/no-listener")
        self.assertIsNotNone(meta["error"]);self.assertLess(time.monotonic()-started,1)

    def test_throttle_retry_after_is_not_evaded(self):
        url=self.server(status=429,body=b"rate-limited",headers={"Retry-After":"120"})
        cfg=self.cfg|{"providers":["hyperliquid"],"data_dir":str(Path(self.tmp.name)/"throttle")}
        calls=[]
        def acquire(route,cfg,stop):
            calls.append(1)
            return fetch(route,cfg,stop,fixture_url=url)
        run(cfg,2,cycles=1,acquire=acquire)
        self.assertEqual(len(calls),1)

    def test_informational_headers_and_chunked_trailers_preserve_entity(self):
        body=self.hl()
        raw=(b"HTTP/1.1 100 Continue\r\nX-Info: yes\r\n\r\n"
             b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nTrailer: X-Proof\r\nConnection: close\r\n\r\n"
             +format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\nX-Proof: retained\r\n\r\n")
        url=self.server(raw_response=raw)
        meta,actual,headers=fetch(ROUTES["hyperliquid"][0],self.cfg,threading.Event(),fixture_url=url)
        self.assertIsNone(meta["error"]);self.assertEqual(actual,body)
        self.assertIn(b"100 Continue",headers);self.assertIn(b"X-Proof: retained",headers)

    def test_fixture_transport_cannot_access_backend_or_claim_actual(self):
        for cfg,url in ((self.cfg,"http://127.0.0.1:55438/"),(self.cfg|{"evidence_class":"actual_public_acquisition"},"http://127.0.0.1:1/")):
            with self.assertRaises(ValueError):
                fetch(ROUTES["hyperliquid"][0],cfg,threading.Event(),fixture_url=url)

    def test_bounded_retries_single_inflight_and_clean_stop(self):
        url=self.server(status=503,body=b"unavailable")
        cfg=self.cfg|{"providers":["hyperliquid"],"retry_base_ms":10,"retry_cap_ms":10}
        cfg["data_dir"]=str(Path(self.tmp.name)/"run")
        calls=[]
        def acquire(route,cfg,stop):
            calls.append(1)
            return fetch(route,cfg,stop,fixture_url=url)
        result=run(cfg,5,cycles=1,acquire=acquire)
        self.assertEqual(len(calls),2);self.assertEqual(result["state"],"stopped")
        s=Store(cfg,readonly=True)
        try:
            self.assertEqual(s.tip(),s.cursor())
            self.assertEqual(s.db.execute("SELECT COUNT(*) FROM requests WHERE completed_seq IS NULL").fetchone()[0],0)
        finally:s.close()

    def test_sigterm_interrupts_request_and_commits_stop(self):
        url=self.server(delay=2,partial=True)
        cfg=self.cfg|{"providers":["hyperliquid"],"data_dir":str(Path(self.tmp.name)/"signal")}
        code='''import json,sys
from verifier.service import run
from verifier.transport import fetch
c=json.loads(sys.stdin.readline());url=sys.stdin.readline().strip()
print(json.dumps(run(c,20,acquire=lambda r,c,s:fetch(r,c,s,fixture_url=url))),flush=True)
'''
        proc=subprocess.Popen([sys.executable,"-c",code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,cwd=ROOT)
        self.addCleanup(lambda: proc.kill() if proc.poll() is None else None)
        proc.stdin.write(json.dumps(cfg)+"\n"+url+"\n");proc.stdin.flush();proc.stdin.close();proc.stdin=None
        deadline=time.monotonic()+5
        ready=False
        while time.monotonic()<deadline:
            try:
                s=Store(cfg,readonly=True)
                ready=s.db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]>0;s.close()
                if ready:break
            except (sqlite3.Error,ValueError):pass
            time.sleep(.02)
        self.assertTrue(ready)
        started=time.monotonic();proc.send_signal(signal.SIGTERM)
        stdout,stderr=proc.communicate(timeout=3)
        self.assertEqual(proc.returncode,0,stderr);self.assertLess(time.monotonic()-started,2)
        self.assertEqual(json.loads(stdout)["state"],"stopped")


if __name__ == "__main__":
    unittest.main()
