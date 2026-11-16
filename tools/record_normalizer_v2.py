"""One bounded actual run, guarded against evading the previous store's cooldowns."""
import fcntl
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from verifier.archive import export_prefix, verify_prefix
from verifier.config import load
from verifier.service import run, health
from verifier.store import Store
from verifier.util import strict_json


def main():
    out=ROOT/'evidence/correction-2'
    if (out/'actual-prefix').exists():
        raise ValueError('An actual prefix is already retained; refusing an implicit repeated run')
    previous=Path(strict_json((ROOT/'config/correction-1.json').read_bytes())['data_dir'])
    newcfg=load(ROOT/'config/correction-2.json')
    if Path(newcfg['data_dir']).exists():
        raise ValueError('New store already exists; inspect its progress/cooldowns before continuing')
    # Hold the prior recorder's shared lock until the new bounded run stops, so
    # its provider state cannot change between inspection and new acquisition.
    with (previous/'writer.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        wal=previous/'verifier.sqlite3-wal'
        if wal.exists() and wal.stat().st_size:
            raise ValueError('Prior store has a nonempty WAL; consistent cooldown inspection required')
        db=sqlite3.connect((previous/'verifier.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            now=time.time_ns()
            decisions=[{'provider':r[0],'trigger_seq':str(r[1]),'decision':strict_json(r[2])}
                       for r in db.execute('SELECT provider,trigger_seq,decision FROM provider_cooldowns')]
            active=[x for x in decisions if x['decision']['state']=='blocked_manual_review'
                    or now<int(x['decision']['observed_ns']) or now<int(x['decision']['until_ns'])]
            preflight={'prior_store':str(previous),'checked_at_ns':str(now),
                       'prior_config_sha256':db.execute('SELECT config_hash FROM settings').fetchone()[0],
                       'prior_raw_through':str(db.execute('SELECT MAX(seq) FROM captures').fetchone()[0]),
                       'prior_normalized_through':str(db.execute('SELECT normalized_through FROM progress').fetchone()[0]),
                       'provider_cooldowns':decisions,'active_cooldowns':active,
                       'prior_writer_shared_lock_held_during_new_acquisition':True,
                       'decision':'abort_new_store' if active else 'new_version_store_permitted_no_active_provider_block',
                       'user_reported_network_change':'Cloudflare WARP enabled; no independent route/hosting attestation'}
            (out/'cooldown-preflight.json').write_text(json.dumps(preflight,indent=2)+'\n')
            if active:
                raise ValueError('Existing provider cooldown prevents acquisition in a new store')
        finally:db.close()
        result=run(newcfg,55,cycles=1)
    store=Store(newcfg,readonly=True)
    try:
        responses=[]
        prices=[]
        for row in store.db.execute('SELECT seq,envelope,body_hash,length(body) size FROM captures ORDER BY seq'):
            meta=strict_json(row['envelope'])
            if meta['kind']!='response':continue
            normalization=strict_json(store.db.execute('SELECT value FROM results WHERE seq=?',(row['seq'],)).fetchone()[0])
            samples=normalization['samples']
            responses.append({'capture_seq':str(row['seq']),'provider':meta['provider'],'route':meta['route'],
                              'status':meta['status'],'error':meta['error'],'body_sha256':row['body_hash'],'body_bytes':str(row['size']),
                              'metadata':meta,'normalization':normalization})
            prices.extend({'capture_seq':str(row['seq']),'body_sha256':row['body_hash'],**s} for s in samples)
        counts={p:sum(s['provider']==p for s in prices) for p in ('gmx','hyperliquid')}
        markets={p:sorted({s['market_id'] for s in prices if s['provider']==p},key=int) for p in counts}
        metadata_capture=next((r for r in responses if r['provider']=='gmx' and r['route']=='tokens'),None)
        metadata_ok=bool(metadata_capture and metadata_capture['status']==200 and metadata_capture['error'] is None
                         and not metadata_capture['normalization']['issues'])
        refs_ok=metadata_ok and all(s['metadata_ref'] and s['metadata_ref']['capture_seq']==metadata_capture['capture_seq']
                                  and s['metadata_ref']['body_sha256']==metadata_capture['body_sha256'] for s in prices if s['provider']=='gmx')
        passed=(len(responses)==3 and all(r['status']==200 and r['error'] is None for r in responses)
                and metadata_ok and refs_ok and markets['gmx']==[str(i) for i in range(9)]
                and markets['hyperliquid']==[str(i) for i in range(9,21)])
        exported=export_prefix(store,out/'actual-prefix',out/'anchors/actual-prefix.sha256')
        readback=verify_prefix(out/'actual-prefix',exported['manifest_sha256'])
        report={'format':'setl8-verifier-normalizer-v2-actual-validation-v1','evidence_class':'actual_public_acquisition',
                'user_reported_network_change':'Cloudflare WARP enabled by user; direct means no application HTTP proxy',
                'normalizer_id':newcfg['normalizer_id'],'run':result,'responses':responses,'price_counts':counts,'market_ids':markets,
                'gmx_metadata_accepted':metadata_ok,'gmx_metadata_references_match':refs_ok,
                'launch_acquisition_target_observed':passed,'health':health(store),'export':exported,'readback':readback,
                'equivalent_independent_corroboration':'unavailable','separate_production_hosting':'unverified'}
        (out/'actual-validation.json').write_text(json.dumps(report,indent=2)+'\n')
        (out/'normalized-prices.json').write_text(json.dumps(prices,indent=2)+'\n')
        print(json.dumps({k:v for k,v in report.items() if k not in ('responses','health')},indent=2))
    finally:store.close()


if __name__=='__main__':
    main()
