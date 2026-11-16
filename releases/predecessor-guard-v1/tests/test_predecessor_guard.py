"""Offline-only guard and two-burst runner scenarios; no external transport."""
from contextlib import contextmanager
import fcntl
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from verifier.btc_burst import CONTEXT, configuration, record_burst, validate_go, ZERO_DIGEST
from verifier.config import ROOT, identity
from verifier.predecessors import Predecessor, PredecessorGuard, GuardBlocked, accepted_inventory
from verifier.store import Store
from verifier.util import canonical, digest, strict_json

NOW = 1792959499000000000


class Clock:
    def __init__(self): self.now, self.mono = NOW, 0
    def wall_ns(self): return self.now
    def monotonic(self): return self.mono
    def step(self, seconds): self.now += int(seconds*10**9); self.mono += seconds
    def wait(self, stop, seconds): self.step(seconds); return stop.is_set()


class GuardFixtures(unittest.TestCase):
    def setUp(self):
        base = ROOT / "data/predecessor-guard-fixtures"
        base.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=base)
        self.root = Path(self.tmp.name)
        self.control, self.owned = self.root/"control", self.root/"owned"
        self.clock = Clock()
        self.cfg = configuration(self.owned, "fixture")
        self.prior_cfg = configuration(self.root/"prior", "fixture")
        self.prior = Store(self.prior_cfg); self.prior.close()
        self.entry = Predecessor(self.root/"prior", identity(self.prior_cfg))
        self.owned_entry = Predecessor(self.owned, identity(self.cfg), owned=True)
        self.calls = []
        self.behavior = None
        self.context = CONTEXT | {"account": "8VeHbnGd9jShAcj6MuxAWj1jrKZDKAnTTjNyU2138YNg",
                                  "account_config_sha256": "a"*64, "review_evidence_ref": "offline-fixture-context"}

    def tearDown(self): self.tmp.cleanup()

    def guard(self, **kwargs):
        return PredecessorGuard(self.root, self.control, [self.entry, self.owned_entry], self.clock, "fixture", **kwargs)

    def response(self, cfg=None, header=None, *, status=429, error=None, recv=NOW):
        cfg = cfg or self.prior_cfg
        s = Store(cfg)
        try:
            n = s.tip(); key = "request-"+str(n)
            s.append("start-"+key, {"kind":"request_started", "request_id":key, "recv_ns":str(recv)})
            raw = b"HTTP/1.1 " + str(status).encode() + b" Test\r\n" + (b"Retry-After: "+header+b"\r\n" if header is not None else b"") + b"\r\n"
            s.append(key, {"kind":"response", "provider":"gmx", "route":"tokens", "request_id":key,
                           "recv_ns":str(recv), "status":status,"error":error}, b"{}", raw)
            s.drain()
        finally: s.close()

    @contextmanager
    def edit_prior(self):
        s = Store(self.prior_cfg)
        try: yield s
        finally: s.close()

    def go(self, phase="open"):
        return {"format":"setl8-btc-acquisition-go-v1", "phase":phase, "approval_ref":"fixture-no-human-authorization",
                "context_sha256":digest(canonical(self.context)), "config_sha256":identity(self.cfg),
                "issued_ns":str(self.clock.now), "expires_ns":str(self.clock.now+60*10**9)}

    def acquire(self, route, cfg, stop):
        self.calls.append(route[0])
        if self.behavior: self.behavior(route)
        self.clock.step(.2)
        prefix = ROOT/"evidence/correction-2/actual-prefix"
        records = [strict_json(x) for x in (prefix/"captures.jsonl").read_bytes().splitlines()]
        raw = (prefix/"blobs"/(records[2 if route[0]=="tokens" else 4]["body_sha256"]+".bin")).read_bytes()
        if route[0] == "tickers":
            data = strict_json(raw)
            for row in data: row["updatedAt"] = self.clock.now//10**6
            raw = canonical(data)
        return {"kind":"response","route":route[0],"status":200,"error":None,"recv_ns":str(self.clock.now),
                "body_complete":True,"content_encoding":"identity"}, raw, b"HTTP/1.1 200 OK\r\n\r\n"

    def burst(self, phase="open", **kwargs):
        return record_burst(self.cfg, phase, self.go(phase), self.context, self.root, self.control,
                            [self.entry,self.owned_entry], self.root/(phase+"-evidence"), acquire=kwargs.get("acquire",self.acquire), clock=self.clock)

    def test_clear_inventory_holds_predecessor_shared_lock_and_releases_it(self):
        with self.guard().hold() as guard:
            with (self.root/"prior/writer.lock").open("rb") as f:
                with self.assertRaises(BlockingIOError): fcntl.flock(f, fcntl.LOCK_EX|fcntl.LOCK_NB)
            guard.before_request()
            self.assertEqual(len(guard.receipt["stores"]),1)
        with (self.root/"prior/writer.lock").open("rb") as f: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)

    def test_long_numeric_and_http_date_blocks_survive_new_guard_and_future_owned_store(self):
        for header in (b"3600", b"Sun, 25 Oct 2026 21:00:00 GMT"):
            with self.subTest(header=header):
                # This controlled time is earlier than that HTTP-date.
                self.response(header=header)
                for _ in range(2):
                    with self.assertRaises(GuardBlocked):
                        with self.guard().hold(): self.fail("must not yield")
        self.assertFalse(self.owned.exists())

    def test_manual_and_huge_header_blocks_do_not_default_to_short_wait(self):
        for header in (b"malformed", b"9"*200):
            self.response(header=header)
            with self.assertRaisesRegex(GuardBlocked,"manual"):
                with self.guard().hold(): pass

    def test_expired_cooldown_passes_but_a_regressed_wall_clock_does_not(self):
        self.response(header=b"1")
        self.clock.step(2)
        with self.guard().hold(): pass
        self.clock.now = NOW-1
        with self.assertRaisesRegex(GuardBlocked,"regressed"):
            with self.guard().hold(): pass

    def test_missing_or_forged_projection_is_detected_from_all_raw_responses(self):
        self.response(header=b"3600")
        with self.edit_prior() as s:
            s.db.execute("DELETE FROM provider_cooldowns"); s.db.commit()
        with self.assertRaisesRegex(GuardBlocked,"projection"):
            with self.guard().hold(): pass

    def test_raw_hash_corruption_is_not_accepted_as_an_empty_projection(self):
        self.response(status=200)
        with self.edit_prior() as s:
            s.db.execute("DROP TRIGGER immutable_captures_UPDATE")
            s.db.execute("UPDATE captures SET headers=? WHERE seq=2",(b"corrupt",));s.db.commit()
        with self.assertRaisesRegex(GuardBlocked,"integrity"):
            with self.guard().hold(): pass

    def test_busy_writer_and_global_runner_lock_fail_without_waiting(self):
        with self.edit_prior() as s, s.writer():
            start = time.monotonic()
            with self.assertRaises(GuardBlocked):
                with self.guard().hold(): pass
            self.assertLess(time.monotonic()-start,.5)
        with self.guard().hold():
            with self.assertRaises(GuardBlocked):
                with self.guard().hold(): pass

    def test_nonempty_wal_or_journal_never_uses_immutable_read(self):
        for name in ("verifier.sqlite3-wal","verifier.sqlite3-journal"):
            path=self.root/"prior"/name;path.write_bytes(b"unknown pending transaction")
            with self.assertRaisesRegex(GuardBlocked,"WAL/journal"):
                with self.guard().hold(): pass
            path.unlink()

    def test_unknown_actual_or_corrupt_store_blocks_instead_of_being_omitted(self):
        cfg=configuration(self.root/"unknown", "actual_public_acquisition")
        s=Store(cfg);s.close()  # Synthetic forbidden-state construction, no transport.
        with self.assertRaisesRegex(GuardBlocked,"unregistered"):
            with self.guard().hold(): pass

    def test_orphan_sidecar_missing_predecessor_and_symlink_are_unknown(self):
        orphan=self.root/"orphan";orphan.mkdir();(orphan/"verifier.sqlite3-wal").write_bytes(b"x")
        with self.assertRaises(GuardBlocked):
            with self.guard().hold(): pass
        (orphan/"verifier.sqlite3-wal").unlink();orphan.rmdir()
        link=self.root/"alias";link.symlink_to(self.root/"prior",target_is_directory=True)
        with self.assertRaisesRegex(GuardBlocked,"symlink"):
            with self.guard().hold(): pass
        link.unlink()
        self.entry=Predecessor(self.root/"missing",identity(self.prior_cfg))
        with self.assertRaisesRegex(GuardBlocked,"missing"):
            with self.guard().hold(): pass

    def test_wrong_config_pinned_cutoff_and_legacy_identity_fail_closed(self):
        self.entry=Predecessor(self.root/"prior","a"*64)
        with self.assertRaisesRegex(GuardBlocked,"identity"):
            with self.guard().hold(): pass
        self.entry=Predecessor(self.root/"prior",identity(self.prior_cfg),through=3)
        with self.assertRaisesRegex(GuardBlocked,"cutoff"):
            with self.guard().hold(): pass
        self.entry=Predecessor(self.root/"prior",identity(self.prior_cfg),legacy=True)
        with self.assertRaisesRegex(GuardBlocked,"legacy"):
            self.guard()

    def test_legacy_known_prefix_can_pass_only_without_cooldown_bearing_responses(self):
        cfg=self.prior_cfg|{"cooldown_policy":None}
        self.prior_cfg=cfg
        # Recreate an explicitly historical schema with an exactly pinned chain.
        for p in (self.root/"prior").iterdir():p.unlink()
        s=Store(cfg);s.db.execute("DROP TABLE provider_cooldowns");s.close()
        self.response(cfg,status=200)
        s=Store(cfg);tip=s.tip();chain=s.get(tip)["chain_hash"];s.close()
        self.entry=Predecessor(self.root/"prior",identity(cfg),tip,chain,legacy=True)
        with self.guard().hold() as g:self.assertTrue(g.receipt["stores"][0]["legacy_no_cooldown_bearing_response"])
        self.response(cfg,header=b"3600")
        s=Store(cfg);tip=s.tip();chain=s.get(tip)["chain_hash"];s.close()
        self.entry=Predecessor(self.root/"prior",identity(cfg),tip,chain,legacy=True)
        with self.assertRaisesRegex(GuardBlocked,"legacy history"):
            with self.guard().hold():pass

    def test_owned_store_is_included_in_next_guard_and_cannot_reset_cooldown(self):
        self.response(self.cfg,header=b"3600")
        with self.assertRaisesRegex(GuardBlocked,"cooldown active"):
            with self.guard().hold():pass

    def test_unfinished_request_and_normalization_backlog_block_before_acquisition(self):
        s=Store(self.prior_cfg)
        s.append("pending",{"kind":"request_started","request_id":"pending","recv_ns":str(NOW)})
        s.close()
        with self.assertRaisesRegex(GuardBlocked,"unfinished"):
            with self.guard().hold():pass
        self.assertFalse(self.owned.exists())

    def test_new_store_or_regressed_clock_between_requests_is_refused(self):
        with self.guard().hold() as g:
            s=Store(configuration(self.root/"new-unknown","fixture"));s.close()
            with self.assertRaisesRegex(GuardBlocked,"unknown store"):g.before_request()
        with self.guard().hold() as g:
            self.clock.now-=1
            with self.assertRaisesRegex(GuardBlocked,"regressed"):g.before_request()

    def test_inventory_time_and_directory_count_bounds(self):
        with patch("verifier.predecessors.CHECK_SECONDS",0),self.assertRaises(GuardBlocked):
            with self.guard().hold():pass
        for n in range(257):(self.root/("empty"+str(n))).mkdir()
        with self.assertRaisesRegex(GuardBlocked,"enumeration"):
            with self.guard().hold():pass

    def test_no_go_expired_go_mapping_or_context_drift_never_creates_owned_store(self):
        for field,value in (("expires_ns",str(NOW)),("context_sha256","b"*64),("phase","close")):
            go=self.go();go[field]=value
            with self.subTest(field=field),self.assertRaises(GuardBlocked):
                record_burst(self.cfg,"open",go,self.context,self.root,self.control,[self.entry,self.owned_entry],self.root/"no-evidence",acquire=self.acquire,clock=self.clock)
        context=self.context|{"source":"255"}
        go=self.go();go['context_sha256']=digest(canonical(context))
        with self.assertRaises(GuardBlocked):validate_go(go,context,self.cfg,"open",self.clock)
        self.assertFalse(self.owned.exists());self.assertEqual(self.calls,[])

    def test_blocked_predecessor_runner_never_calls_transport_or_creates_owned_store(self):
        self.response(header=b"3600")
        with self.assertRaises(GuardBlocked):self.burst()
        self.assertEqual(self.calls,[]);self.assertFalse(self.owned.exists())

    def test_two_offline_bursts_export_exact_prices_and_third_attempt_is_impossible(self):
        opened=self.burst()
        self.assertEqual(opened['state'],'new_btc_recorded',opened)
        self.assertEqual(opened['provider_calls'],['tokens','tickers'])
        evidence=strict_json((self.root/'open-evidence/btc-evidence.json').read_bytes())
        self.assertEqual(evidence['canonical_unsigned_source_digest'],ZERO_DIGEST)
        self.assertIsNone(evidence['backend_received_ns'])
        self.assertEqual(evidence['observation']['sample']['feed_id'],CONTEXT['feed_id'])
        self.clock.step(5)
        closed=self.burst('close')
        self.assertEqual(closed['state'],'new_btc_recorded',closed)
        self.assertEqual(len(self.calls),4)
        self.assertEqual(closed['through'],'12')
        with self.assertRaises(GuardBlocked):self.burst('open')
        with self.assertRaises(GuardBlocked):self.burst('close')
        self.assertEqual(len(self.calls),4)

    def test_failure_consumes_attempt_and_close_cannot_follow_failed_open(self):
        def throttled(route,cfg,stop):
            self.calls.append(route[0])
            return {'kind':'response','route':route[0],'status':429,'error':None,'recv_ns':str(self.clock.now)},b'blocked',b'HTTP/1.1 429 Test\r\nRetry-After: 3600\r\n\r\n'
        result=self.burst(acquire=throttled)
        self.assertEqual(result['state'],'acquisition_unavailable')
        self.assertEqual(self.calls,['tokens'])
        self.assertFalse((self.root/'open-evidence/btc-evidence.json').exists())
        with self.assertRaises(GuardBlocked):self.burst('close')
        self.assertEqual(self.calls,['tokens'])

    def test_unknown_store_appearing_during_burst_aborts_before_second_call(self):
        def behavior(route):
            if route[0]=='tokens':
                s=Store(configuration(self.root/'unregistered','fixture'));s.close()
        self.behavior=behavior
        result=self.burst()
        self.assertEqual(result['state'],'acquisition_unavailable')
        self.assertEqual(self.calls,['tokens'])

    def test_production_inventory_is_pinned_without_opening_or_mutating_actual_stores(self):
        entries=accepted_inventory(ROOT,configuration(ROOT/'data/devnet-btc-on-demand-v1'))
        self.assertEqual([e.through for e in entries],[42,16,8,None])
        self.assertTrue(entries[-1].owned);self.assertTrue(entries[0].legacy)

    def test_stale_payload_is_retained_but_never_becomes_a_ready_btc_candidate(self):
        def stale(route,cfg,stop):
            meta,body,headers=self.acquire(route,cfg,stop)
            if route[0]=='tickers':
                rows=strict_json(body)
                for row in rows:row['updatedAt']-=20000
                body=canonical(rows)
            return meta,body,headers
        result=self.burst(acquire=stale)
        self.assertEqual(result['state'],'acquisition_unavailable')
        self.assertIn('stale',result['candidate_reason'])
        self.assertTrue((self.root/'open-evidence/prefix/manifest.json').exists())
        self.assertFalse((self.root/'open-evidence/btc-evidence.json').exists())

    def test_incomplete_body_cannot_produce_a_successful_candidate(self):
        def incomplete(route,cfg,stop):
            meta,body,headers=self.acquire(route,cfg,stop);meta['body_complete']=False
            return meta,body,headers
        result=self.burst(acquire=incomplete)
        self.assertEqual(result['state'],'acquisition_unavailable')
        self.assertEqual(result['export_error'],'GuardBlocked')
        self.assertFalse((self.root/'open-evidence/btc-evidence.json').exists())

    def test_shutdown_and_expiry_between_routes_are_bounded_and_make_no_extra_calls(self):
        stop=threading.Event();stop.set()
        result=record_burst(self.cfg,'open',self.go(),self.context,self.root,self.control,
                            [self.entry,self.owned_entry],self.root/'stopped-evidence',acquire=self.acquire,clock=self.clock,stop=stop)
        self.assertEqual(result['state'],'acquisition_unavailable');self.assertEqual(self.calls,[])

    def test_go_expiry_during_first_route_refuses_second_route(self):
        def expire(route):self.clock.step(61)
        self.behavior=expire
        result=self.burst()
        self.assertEqual(result['state'],'acquisition_unavailable');self.assertEqual(self.calls,['tokens'])

    def test_close_refuses_unreviewed_owned_prefix_extension(self):
        self.assertEqual(self.burst()['state'],'new_btc_recorded')
        s=Store(self.cfg)
        s.append('unexpected',{'kind':'session_end','recv_ns':str(self.clock.now)});s.drain();s.close()
        self.clock.step(5)
        with self.assertRaisesRegex(GuardBlocked,'owned-prefix'):self.burst('close')
        self.assertEqual(self.calls,['tokens','tickers'])


if __name__=='__main__':unittest.main()
