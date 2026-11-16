"""Check untouched v1 evidence and read it using its frozen matching source."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'evidence/correction-1'
FROZEN=ROOT/'releases/milestone-1-original'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    baseline=json.loads((OUT/'preservation-baseline.json').read_text())
    source=json.loads((OUT/'original-source-snapshot.json').read_text())
    mismatches=[]
    protected=[]
    changed_sources=[]
    for rel,expected in baseline.items():
        path=ROOT/rel
        if Path(rel).parts[0] in ('verifier','tests','tools'):
            if not path.is_file() or sha(path)!=expected:
                changed_sources.append(rel)
            if sha(FROZEN/rel)!=expected:
                mismatches.append('frozen-original:'+rel)
        else:
            protected.append(rel)
            if not path.is_file() or sha(path)!=expected:
                mismatches.append(rel)
    for rel,expected in source.items():
        if sha(FROZEN/rel)!=expected:
            mismatches.append('source-snapshot:'+rel)
    if mismatches:
        raise ValueError('Original preservation mismatch: '+str(mismatches))
    env=os.environ.copy()
    env['PYTHONPATH']=str(FROZEN)
    env['PYTHONDONTWRITEBYTECODE']='1'
    env['PYTHONNOUSERSITE']='1'
    readbacks=[]
    for name in ('public-attempt-1','public-final','fixture-prefix'):
        r=subprocess.run([sys.executable,'-m','verifier','verify',str(ROOT/'evidence'/name),
                          '--anchor',str(ROOT/'evidence/anchors'/f'{name}.sha256')],
                         cwd=FROZEN,env=env,capture_output=True,text=True,timeout=30,check=True)
        readbacks.append(json.loads(r.stdout))
    report={'format':'setl8-verifier-preservation-check-v1','protected_original_files_checked':len(protected),
            'protected_original_file_sha256':{rel:baseline[rel] for rel in protected},
            'frozen_source_files_checked':len(source),'changed_implementation_sources':changed_sources,
            'original_source_snapshot':str(FROZEN),'original_source_snapshot_manifest_sha256':sha(OUT/'original-source-snapshot.json'),
            'preservation_baseline_sha256':sha(OUT/'preservation-baseline.json'),
            'mismatches':mismatches,'original_archive_readbacks_with_matching_source':readbacks}
    (OUT/'preservation-check.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='protected_original_file_sha256'},indent=2))


if __name__=='__main__':
    main()
