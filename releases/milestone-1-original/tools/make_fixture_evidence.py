"""Create one explicitly synthetic review archive, separate from actual acquisition."""
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from verifier.archive import export_prefix, verify_prefix
from verifier.config import load
from verifier.service import recover
from verifier.store import Store
from verifier.util import canonical, digest


def main():
    dest,anchor=ROOT/"evidence/fixture-prefix",ROOT/"evidence/anchors/fixture-prefix.sha256"
    if dest.exists() or anchor.exists():
        raise ValueError("fixture evidence already exists; refusing to overwrite")
    with tempfile.TemporaryDirectory(prefix="setl8-verifier-demo-",dir=Path(tempfile.gettempdir()).resolve()) as tmp:
        cfg=load(ROOT/"config/local.json")|{"data_dir":tmp,"evidence_class":"fixture","host_failure_domain":"disposable-synthetic-fixture","network_provider":"no-network-fixture"}
        s=Store(cfg)
        try:
            counter=0
            def capture(body,provider,route,error=None):
                nonlocal counter
                counter+=1
                request_id="fixture-"+str(counter)
                s.append("start-"+request_id,{"kind":"request_started","request_id":request_id,"recv_ns":"1700000000000000000","fixture":True})
                s.append(request_id,{"kind":"response","provider":provider,"route":route,"status":200,"error":error,
                                     "request_id":request_id,"recv_ns":str(1700000000000000000+counter),"fixture":True},body)
            gmx=[m for m in cfg["catalog"]["markets"] if m["source"]=="2"]
            tokens=[{"symbol":m["symbol"],"address":"0x"+digest(m["symbol"].encode())[:40],"decimals":18} for m in gmx]
            capture(canonical(tokens),"gmx","tokens")
            tickers=[{"tokenSymbol":t["symbol"],"tokenAddress":t["address"],"minPrice":"1000000000000","maxPrice":"1000000000001","updatedAt":1700000000123} for t in tokens]
            capture(canonical(tickers),"gmx","tickers")
            capture(canonical(tickers),"gmx","tickers")
            tickers[0]["maxPrice"]="2000000000000"
            capture(canonical(tickers),"gmx","tickers")
            names=[m["symbol"] for m in cfg["catalog"]["markets"] if m["source"]=="4"]
            hl=canonical([{"universe":[{"name":n} for n in names]},[{"oraclePx":"123.000000000000000001"} for _ in names]])
            capture(hl,"hyperliquid","xyz_contexts")
            capture(b"\xff\x00malformed-fixture","hyperliquid","xyz_contexts")
            capture(b'{"partial":',"hyperliquid","xyz_contexts",error="fixture_interrupted_read")
            s.append("unfinished-start",{"kind":"request_started","request_id":"unfinished","recv_ns":"1700000000000000010","fixture":True})
            recover(s)
            info=export_prefix(s,dest,anchor)
            verified=verify_prefix(dest,info["manifest_sha256"])
            (ROOT/"evidence/fixture-readback.json").write_text(json.dumps(verified,indent=2)+"\n")
            print(json.dumps({"export":info,"readback":verified},indent=2))
        finally:
            s.close()


if __name__=="__main__":
    main()
