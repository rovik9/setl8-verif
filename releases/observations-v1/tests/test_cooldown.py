"""Controlled-clock regressions; no public network, real waits or altered original stores."""
from datetime import datetime, timezone
from email.utils import format_datetime
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from verifier.archive import export_prefix, verify_prefix
from verifier.config import load, ROOT
from verifier.cooldown import parse_cooldown, ProviderGate, MAX_NS
from verifier.service import run
from verifier.store import Store
from verifier.transport import ROUTES
from verifier.util import canonical, strict_json

NOW = 1793000000 * 10**9


class Clock:
    def __init__(self, wall=NOW, stop_after_wait=False):
        self.wall, self.mono, self.waits = wall, 0, []
        self.stop_after_wait = stop_after_wait

    def wall_ns(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def wait(self, stop, seconds):
        if stop.is_set():
            return True
        self.waits.append(seconds)
        self.wall += round(seconds * 10**9)
        self.mono += seconds
        if self.stop_after_wait:
            stop.set()
        return stop.is_set()


def header(value, status=429):
    return b"HTTP/1.1 " + str(status).encode() + b" Fixture\r\nRetry-After: " + value + b"\r\n\r\n"


class Cooldown(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="setl8-cooldown-fixture-", dir=Path(tempfile.gettempdir()).resolve())
        self.cfg = load(ROOT/"config/correction-1.json") | {"data_dir":self.tmp.name,"evidence_class":"fixture",
                   "min_free_bytes":0,"interval_ms":1000,"max_attempts":2,"retry_base_ms":10,"retry_cap_ms":10}

    def tearDown(self):
        self.tmp.cleanup()

    def decision(self, raw, observed=NOW):
        return parse_cooldown({"provider":"gmx","recv_ns":str(observed),"status":429},header(raw),self.cfg)

    def acquire(self, clock, value=b"120", throttle_provider="gmx"):
        calls=[]
        def request(route,cfg,stop):
            provider=next(p for p,rs in ROUTES.items() if route in rs)
            calls.append((provider,route[0],clock.wall_ns()))
            status=429 if provider==throttle_provider else 200
            raw=header(value,status) if status==429 else b"HTTP/1.1 200 OK\r\n\r\n"
            return {"kind":"response","provider":provider,"route":route[0],"endpoint":route[2],"status":status,
                    "error":None,"recv_ns":str(clock.wall_ns()),"start_ns":str(clock.wall_ns())},b"[]",raw
        return calls,request

    def records(self):
        s=Store(self.cfg,readonly=True)
        try:
            return [strict_json(r[0]) for r in s.db.execute("SELECT envelope FROM captures ORDER BY seq")]
        finally:s.close()

    def test_long_cooldown_covers_all_routes_and_multiple_cycles(self):
        clock=Clock();calls,acquire=self.acquire(clock)
        result=run(self.cfg,10,cycles=4,clock=clock,acquire=acquire)
        self.assertEqual(result["cycles"],"4")
        self.assertEqual([r[1] for r in calls if r[0]=="gmx"],["tokens"])
        self.assertEqual(sum(r[0]=="hyperliquid" for r in calls),4)
        deferred=[r for r in self.records() if r["kind"]=="provider_acquisition_deferred"]
        self.assertEqual(len(deferred),4)
        self.assertTrue(all(r["scope"]=="provider" and r["deferred_routes"]==["tokens","tickers"] for r in deferred))
        self.assertEqual(deferred[0]["cooldown_decision"]["until_ns"],str(NOW+120*10**9))
        self.assertTrue(all(wait <= 1 for wait in clock.waits))

    def test_restart_before_expiry_never_acquires_provider(self):
        clock=Clock();calls,acquire=self.acquire(clock)
        run(self.cfg,5,cycles=1,clock=clock,acquire=acquire)
        restarted=Clock(wall=NOW+10*10**9);calls2,acquire2=self.acquire(restarted)
        run(self.cfg,5,cycles=3,clock=restarted,acquire=acquire2)
        self.assertTrue(all(p!="gmx" for p,_,_ in calls2))

    def test_crash_after_response_commit_preserves_cooldown_before_normalization(self):
        code='''import json,os,sys
from verifier.store import Store
p=json.loads(sys.stdin.read());s=Store(p['cfg'])
s.append('crash-start',{'kind':'request_started','request_id':'crash','recv_ns':str(p['now'])})
s.append('crash',{'kind':'response','request_id':'crash','provider':'gmx','route':'tokens','status':429,'error':None,'recv_ns':str(p['now'])},b'[]',b'HTTP/1.1 429 Limit\\r\\nRetry-After: 120\\r\\n\\r\\n')
os._exit(9)
'''
        result=subprocess.run([sys.executable,"-c",code],input=json.dumps({"cfg":self.cfg,"now":NOW}),text=True,cwd=ROOT,timeout=5)
        self.assertEqual(result.returncode,9)
        clock=Clock(NOW+10*10**9);calls,acquire=self.acquire(clock)
        run(self.cfg,5,cycles=2,clock=clock,acquire=acquire)
        self.assertTrue(all(p!="gmx" for p,_,_ in calls))

    def test_provider_scope_survives_a_route_hostname_change(self):
        clock=Clock();calls,acquire=self.acquire(clock)
        run(self.cfg,5,cycles=1,clock=clock,acquire=acquire)
        changed=[(name,method,url.replace('arbitrum-api.gmxinfra.io','arbitrum-api-fallback.gmxinfra.io'),body)
                 for name,method,url,body in ROUTES['gmx']]
        clock2=Clock(NOW+10*10**9)
        with patch.dict(ROUTES,{'gmx':changed}):
            calls2,acquire2=self.acquire(clock2)
            run(self.cfg,5,cycles=2,clock=clock2,acquire=acquire2)
        self.assertTrue(all(p!="gmx" for p,_,_ in calls2))

    def test_restart_after_expiry_permits_acquisition(self):
        clock=Clock();calls,acquire=self.acquire(clock,value=b"2")
        run(self.cfg,5,cycles=1,clock=clock,acquire=acquire)
        later=Clock(NOW+3*10**9);calls2,acquire2=self.acquire(later,value=b"2")
        run(self.cfg,5,cycles=1,clock=later,acquire=acquire2)
        self.assertEqual(sum(p=="gmx" for p,_,_ in calls2),1)

    def test_numeric_and_all_valid_http_date_forms(self):
        self.assertEqual(self.decision(b"120")["until_ns"],str(NOW+120*10**9))
        future=datetime.fromtimestamp(NOW//10**9+120,timezone.utc)
        for raw in (format_datetime(future,usegmt=True),future.strftime("%A, %d-%b-%y %H:%M:%S GMT"),future.strftime("%a %b %e %H:%M:%S %Y")):
            with self.subTest(raw=raw):
                d=self.decision(raw.encode());self.assertEqual(d["until_ns"],str(NOW+120*10**9))
                self.assertEqual(d["parsed_forms"],["HTTP-date"])
        # The obsolete two-digit year is resolved relative to the full 50-year
        # boundary, not email.utils' fixed 1969 pivot or just the year number.
        for date in (datetime(2076,10,1,tzinfo=timezone.utc),datetime(1976,11,1,tzinfo=timezone.utc)):
            d=self.decision(date.strftime("%A, %d-%b-%y %H:%M:%S GMT").encode())
            self.assertEqual(d["requested_until_ns"],str(int(date.timestamp())*10**9))

    def test_http_date_cooldown_spans_polling_and_restart(self):
        future=datetime.fromtimestamp(NOW//10**9+120,timezone.utc)
        clock=Clock();calls,acquire=self.acquire(clock,format_datetime(future,usegmt=True).encode())
        run(self.cfg,5,cycles=3,clock=clock,acquire=acquire)
        restarted=Clock(NOW+20*10**9);calls2,acquire2=self.acquire(restarted)
        run(self.cfg,5,cycles=2,clock=restarted,acquire=acquire2)
        self.assertEqual(sum(p=="gmx" for p,_,_ in calls),1)
        self.assertTrue(all(p!="gmx" for p,_,_ in calls2))

    def test_large_numeric_is_not_truncated_or_defaulted(self):
        for value in (b"99999999999",b"9"*5000,str(MAX_NS).encode()):
            with self.subTest(digits=len(value)):
                d=self.decision(value)
                self.assertEqual(d["state"],"blocked_manual_review")
                self.assertIsNone(d["until_ns"])
                self.assertEqual(d["reason"],"delay_exceeds_representable_deadline")
        self.assertEqual(self.decision(b"0"*5000+b"120")["until_ns"],str(NOW+120*10**9))

    def test_past_dates_zero_and_malformed_values_are_conservative(self):
        past=format_datetime(datetime.fromtimestamp(NOW//10**9-60,timezone.utc),usegmt=True).encode()
        for raw in (b"0",past):
            self.assertEqual(self.decision(raw)["until_ns"],str(NOW+10**9))
            self.assertEqual(self.decision(raw)["reason"],"minimum_floor_for_past_or_zero")
        for raw in (b"",b"-1",b"1.5",b"1e10",b"tomorrow",b"120, 30",b"Wed, 99 Oct 2026 00:00:00 GMT",b"\xff"):
            with self.subTest(raw=raw):
                self.assertEqual(self.decision(raw)["state"],"blocked_manual_review")

    def test_malformed_and_huge_values_stay_blocked_after_restart(self):
        for raw in (b"malformed",b"9"*5000):
            cfg=self.cfg|{"data_dir":str(Path(self.tmp.name)/str(len(raw)))}
            first=Clock();calls,acquire=self.acquire(first,raw)
            run(cfg,5,cycles=3,clock=first,acquire=acquire)
            later=Clock(NOW+3600*10**9);calls2,acquire2=self.acquire(later)
            run(cfg,5,cycles=2,clock=later,acquire=acquire2)
            self.assertEqual(sum(p=="gmx" for p,_,_ in calls),1)
            self.assertTrue(all(p!="gmx" for p,_,_ in calls2))

    def test_duplicate_headers_strictest_wins_and_bad_duplicate_blocks(self):
        meta={"provider":"gmx","recv_ns":str(NOW),"status":429}
        raw=header(b"2").replace(b"\r\n\r\n",b"\r\nRetry-After: 120\r\n\r\n")
        self.assertEqual(parse_cooldown(meta,raw,self.cfg)["until_ns"],str(NOW+120*10**9))
        raw=header(b"120").replace(b"\r\n\r\n",b"\r\nRetry-After: bogus\r\n\r\n")
        self.assertEqual(parse_cooldown(meta,raw,self.cfg)["state"],"blocked_manual_review")

    def test_incomplete_final_headers_or_folding_are_never_a_short_retry(self):
        meta={"provider":"gmx","recv_ns":str(NOW),"status":429}
        for raw in (b"HTTP/1.1 429 Limit\r\nRetry-After: 12", b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 429 Limit\r\nRetry-After: 12",
                    b"HTTP/1.1 429 Limit\r\nRetry-After: 12\r\n 000000\r\n\r\n"):
            self.assertEqual(parse_cooldown(meta,raw,self.cfg)["state"],"blocked_manual_review")

    def test_missing_throttle_header_and_regressed_clock(self):
        d=parse_cooldown({"provider":"gmx","recv_ns":str(NOW),"status":429},b"HTTP/1.1 429 Limit\r\n\r\n",self.cfg)
        self.assertEqual(d["until_ns"],str(NOW+60*10**9))
        unsafe=parse_cooldown({"provider":"gmx","recv_ns":str(MAX_NS-10**9),"status":429},b"HTTP/1.1 429 Limit\r\n\r\n",self.cfg)
        self.assertEqual(unsafe["state"],"blocked_manual_review")
        clock=Clock();calls,acquire=self.acquire(clock)
        run(self.cfg,5,cycles=1,clock=clock,acquire=acquire)
        regressed=Clock(NOW-10**9);calls2,acquire2=self.acquire(regressed)
        run(self.cfg,1,cycles=1,clock=regressed,acquire=acquire2)
        self.assertTrue(all(p!="gmx" for p,_,_ in calls2))

    def test_multiple_deadlines_never_shorten_and_manual_block_dominates(self):
        s=Store(self.cfg)
        try:
            for i,value in enumerate((b"120",b"2",b"bad",b"999")):
                key=str(i)
                s.append("start"+key,{"kind":"request_started","request_id":key,"recv_ns":str(NOW)})
                s.append(key,{"kind":"response","request_id":key,"provider":"gmx","route":"tokens","status":429,
                              "error":None,"recv_ns":str(NOW)},b"[]",header(value))
                row=s.db.execute("SELECT decision FROM provider_cooldowns WHERE provider='gmx'").fetchone()
                decision=strict_json(row[0])
                if i < 2:self.assertEqual(decision["until_ns"],str(NOW+120*10**9))
                else:self.assertEqual(decision["state"],"blocked_manual_review")
        finally:s.close()

    def test_duration_and_shutdown_do_not_wait_for_cooldown(self):
        cfg=self.cfg|{"providers":["gmx"]}
        clock=Clock();calls,acquire=self.acquire(clock)
        result=run(cfg,2.5,clock=clock,acquire=acquire)
        self.assertEqual(clock.monotonic(),2.5);self.assertEqual(result["state"],"stopped")
        self.assertEqual(len(calls),1)
        stop=threading.Event();clock2=Clock(NOW+3*10**9,stop_after_wait=True)
        calls2,acquire2=self.acquire(clock2)
        result=run(cfg,100,clock=clock2,stop=stop,acquire=acquire2)
        self.assertEqual(result["state"],"stopped");self.assertTrue(stop.is_set())
        self.assertEqual(clock2.waits,[1]);self.assertEqual(calls2,[])

    def test_wall_clock_forward_does_not_erase_session_monotonic_floor(self):
        clock=Clock();calls,acquire=self.acquire(clock)
        run(self.cfg,5,cycles=1,clock=clock,acquire=acquire)
        s=Store(self.cfg)
        try:
            gate=ProviderGate(s,clock);self.assertIsNotNone(gate.deferred("gmx"))
            clock.wall += 3600*10**9
            self.assertIsNotNone(gate.deferred("gmx"))
            clock.mono += 121
            self.assertIsNone(gate.deferred("gmx"))
        finally:s.close()

    def test_raw_header_and_cooldown_commit_together_and_replay(self):
        clock=Clock();calls,acquire=self.acquire(clock,b"9"*5000)
        run(self.cfg,5,cycles=2,clock=clock,acquire=acquire)
        s=Store(self.cfg)
        try:
            row=s.db.execute("SELECT trigger_seq,decision FROM provider_cooldowns WHERE provider='gmx'").fetchone()
            capture=s.get(row[0]);self.assertIn(b"9"*5000,capture["headers"])
            self.assertEqual(strict_json(capture["envelope"])["cooldown_decision"],strict_json(row[1]))
            dest=Path(self.tmp.name)/"export";anchor=Path(self.tmp.name)/"anchor.sha256"
            info=export_prefix(s,dest,anchor)
            self.assertEqual(verify_prefix(dest,info["manifest_sha256"])["deterministic_replay"],"matched")
        finally:s.close()

    def test_response_cooldown_projection_failure_has_no_ack_or_partial_response(self):
        s=Store(self.cfg)
        try:
            s.append("start",{"kind":"request_started","request_id":"req","recv_ns":str(NOW)})
            s.db.execute("CREATE TRIGGER fixture_cooldown_failure BEFORE INSERT ON provider_cooldowns BEGIN SELECT RAISE(ABORT,'fixture'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                s.append("req",{"kind":"response","request_id":"req","provider":"gmx","route":"tokens","status":429,"error":None,"recv_ns":str(NOW)},b"x",header(b"120"))
            self.assertEqual(s.tip(),1)
            self.assertIsNone(s.db.execute("SELECT completed_seq FROM requests").fetchone()[0])
        finally:s.close()

    def test_provider_alias_is_rejected_by_configuration(self):
        path=Path(self.tmp.name)/"alias.json"
        path.write_text(json.dumps({"format":"setl8-verifier-config-v2","providers":["gmx-fallback"]}))
        with self.assertRaises(ValueError):load(path)


if __name__=="__main__":
    unittest.main()
