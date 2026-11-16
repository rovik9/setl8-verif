"""Retained offline cooldown fixture; never opens a network connection."""
from datetime import datetime, timezone
from email.utils import format_datetime
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from verifier.archive import export_prefix, verify_prefix
from verifier.config import load
from verifier.service import run
from verifier.store import Store


class FixtureClock:
    def __init__(self, now):
        self.now, self.mono = now, 0

    def wall_ns(self):
        return self.now

    def monotonic(self):
        return self.mono

    def wait(self, stop, seconds):
        self.now += round(seconds*10**9)
        self.mono += seconds
        return stop.is_set()


def main():
    directory=ROOT/'data/correction-1-cooldown-fixture'
    out=ROOT/'evidence/correction-1'
    if directory.exists() or (out/'cooldown-fixture').exists():
        raise ValueError('Existing correction fixture will not be overwritten')
    cfg=load(ROOT/'config/correction-1.json')|{'data_dir':str(directory),'evidence_class':'fixture',
         'network_provider':'no-network-controlled-clock-fixture','interval_ms':1000}
    now=1793000000*10**9
    calls=[]
    def acquisition(clock):
        def acquire(route,cfg,stop):
            provider='gmx' if route[0] in ('tokens','tickers') else 'hyperliquid'
            value=b'120' if provider=='gmx' else format_datetime(datetime.fromtimestamp(now//10**9+120,timezone.utc),usegmt=True).encode()
            calls.append({'provider':provider,'route':route[0],'at_ns':str(clock.wall_ns())})
            return {'kind':'response','provider':provider,'route':route[0],'endpoint':route[2],'status':429,'error':None,
                    'recv_ns':str(clock.wall_ns()),'fixture':True}, b'controlled throttle fixture', b'HTTP/1.1 429 Fixture\r\nRetry-After: '+value+b'\r\n\r\n'
        return acquire
    first=FixtureClock(now)
    run(cfg,10,cycles=3,clock=first,acquire=acquisition(first))
    restarted=FixtureClock(now+10*10**9)
    run(cfg,10,cycles=2,clock=restarted,acquire=acquisition(restarted))
    store=Store(cfg,readonly=True)
    try:
        exported=export_prefix(store,out/'cooldown-fixture',out/'anchors/cooldown-fixture.sha256')
    finally:store.close()
    verified=verify_prefix(out/'cooldown-fixture',exported['manifest_sha256'])
    report={'evidence_class':'fixture','network_requests_made':0,'simulated_calls':calls,'export':exported,'readback':verified}
    (out/'cooldown-fixture-validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
