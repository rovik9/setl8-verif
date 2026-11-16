"""Preserve pre-v2 outcomes and replay every prior prefix with matching v1 source."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'evidence/correction-2'
FROZEN=ROOT/'releases/pre-gmx-normalizer-v2'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    baseline=json.loads((OUT/'preservation-baseline.json').read_text())
    frozen=json.loads((OUT/'pre-parser-source-snapshot.json').read_text())
    mismatches=[];protected=[];changed=[]
    for rel,expected in baseline.items():
        current=ROOT/rel
        if Path(rel).parts[0] in ('verifier','tests','tools'):
            if not current.is_file() or sha(current)!=expected:changed.append(rel)
            if sha(FROZEN/rel)!=expected:mismatches.append('frozen-original:'+rel)
        else:
            protected.append(rel)
            if not current.is_file() or sha(current)!=expected:mismatches.append(rel)
    for rel,expected in frozen['files'].items():
        if sha(FROZEN/rel)!=expected:mismatches.append('frozen-source:'+rel)
    previous_releases=[]
    for name,manifest in (
        ('milestone-1-original',json.loads((ROOT/'evidence/correction-1/original-source-snapshot.json').read_text())),
        ('correction-1',json.loads((ROOT/'releases/correction-1/SOURCE_MANIFEST.json').read_text()))):
        bad=[rel for rel,h in manifest.items() if sha(ROOT/'releases'/name/rel)!=h]
        mismatches.extend('prior-release:'+name+'/'+rel for rel in bad)
        previous_releases.append({'release':name,'files_checked':len(manifest),'mismatches':bad})
    if mismatches:raise ValueError('Preservation mismatch: '+str(mismatches))
    archives=[
        (ROOT/'evidence/public-attempt-1',ROOT/'evidence/anchors/public-attempt-1.sha256'),
        (ROOT/'evidence/public-final',ROOT/'evidence/anchors/public-final.sha256'),
        (ROOT/'evidence/fixture-prefix',ROOT/'evidence/anchors/fixture-prefix.sha256'),
        (ROOT/'evidence/correction-1/public-attempt',ROOT/'evidence/correction-1/anchors/public-attempt.sha256'),
        (ROOT/'evidence/correction-1/cooldown-fixture',ROOT/'evidence/correction-1/anchors/cooldown-fixture.sha256'),
        (ROOT/'evidence/warp-retry-20261025T200211Z-875000/prefix',ROOT/'evidence/warp-retry-20261025T200211Z-875000/anchors/prefix.sha256')]
    env=os.environ.copy();env.update(PYTHONPATH=str(FROZEN),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1')
    readbacks=[]
    for archive,anchor in archives:
        result=subprocess.run([sys.executable,'-m','verifier','verify',str(archive),'--anchor',str(anchor)],
                              cwd=FROZEN,env=env,capture_output=True,text=True,timeout=30,check=True)
        readbacks.append({'archive':str(archive),'readback':json.loads(result.stdout)})
    report={'format':'setl8-verifier-normalizer-v2-preservation-v1','protected_prior_files_checked':len(protected),
            'protected_prior_file_sha256':{p:baseline[p] for p in protected},'changed_implementation_sources':changed,
            'pre_parser_source_files_checked':len(frozen['files']),'pre_parser_source_manifest_sha256':frozen['manifest_sha256'],
            'previous_releases':previous_releases,'mismatches':mismatches,
            'prior_archive_readbacks_with_matching_v1_source':readbacks}
    (OUT/'preservation-check.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='protected_prior_file_sha256'},indent=2))


if __name__=='__main__':
    main()
