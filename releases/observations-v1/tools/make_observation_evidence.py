"""Retain integration views of prior actual evidence and a separate synthetic history.

No acquisition is performed. Refuse to overwrite any output or existing store.
"""
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from verifier.archive import export_prefix, verify_prefix
from verifier.config import load
from verifier.observations import export_observations
from verifier.store import Store
from verifier.util import canonical, digest, strict_json, write_new

OUT = ROOT / "evidence/integration-1"
FIXTURE_TIME = 1792959499000000000


def save(name, value):
    write_new(OUT / name, canonical(value) + b"\n")


def main():
    fixture_dir = ROOT / "data/integration-observation-fixture"
    if fixture_dir.exists() or (OUT / "observation-validation.json").exists() or (OUT / "actual-page-1.json").exists():
        raise ValueError("new integration evidence/store paths required; retained evidence is never overwritten")
    OUT.mkdir(parents=True, exist_ok=True)
    archive = ROOT / "evidence/correction-2/actual-prefix"
    anchor = ROOT / "evidence/correction-2/anchors/actual-prefix.sha256"
    as_of = str(time.time_ns())
    cursor, pages, observations = None, [], []
    start = time.monotonic()
    while True:
        page = export_observations(archive, anchor, cursor=cursor, limit=3, as_of_ns=as_of)
        again = export_observations(archive, anchor, cursor=cursor, limit=3, as_of_ns=as_of)
        if canonical(again) != canonical(page):
            raise ValueError("fixed archive/time query is not deterministic")
        save("actual-page-" + str(len(pages)+1) + ".json", page)
        pages.append(page)
        observations.extend(o for item in page["page"]["items"] for o in item["observations"])
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    if any(p["cutoff"] != pages[0]["cutoff"] or p["health"] != pages[0]["health"] or p["evaluation"] != pages[0]["evaluation"] for p in pages):
        raise ValueError("page context drift")
    if len(observations) != 21 or {o["sample"]["market_id"] for o in observations} != {str(n) for n in range(21)}:
        raise ValueError("retained actual acquisition does not cover all 21 launch identities")
    actual_elapsed_ms = round((time.monotonic()-start)*1000)
    cfg = load(ROOT / "config/correction-2.json") | {
        "data_dir": str(fixture_dir), "evidence_class": "fixture", "min_free_bytes": 0,
        "host_failure_domain": "synthetic-fixture-no-host", "network_provider": "synthetic-fixture-no-network"}
    store = Store(cfg)
    count = 0
    def marker(kind, **extra):
        nonlocal count
        count += 1
        return store.append("fixture-marker-" + str(count), {"kind": kind, "recv_ns": str(FIXTURE_TIME), **extra})
    def response(provider, route, body, *, status=200, headers=b"", recv=FIXTURE_TIME):
        nonlocal count
        count += 1
        request = "fixture-request-" + str(count)
        store.append("start-"+request, {"kind": "request_started", "recv_ns": str(recv), "request_id": request})
        store.append(request, {"kind": "response", "recv_ns": str(recv), "request_id": request,
                               "provider": provider, "route": route, "status": status, "error": None}, body, headers)
    try:
        marker("session_start", detail="synthetic integration evidence; no network")
        gmx = [m for m in cfg["catalog"]["markets"] if m["source"] == "2"]
        tokens = [{"symbol": m["symbol"], "address": "0x"+format(int(m["market_id"])+1, "040x"), "decimals": 18} for m in gmx]
        response("gmx", "tokens", canonical({"tokens": tokens}))
        response("gmx", "tickers", canonical([{"tokenSymbol": t["symbol"], "tokenAddress": t["address"],
                  "minPrice": "1000000000000", "maxPrice": "1000000000001", "updatedAt": FIXTURE_TIME//10**6} for t in tokens]))
        names = [m["symbol"] for m in cfg["catalog"]["markets"] if m["source"] == "4"]
        response("hyperliquid", "xyz_contexts", canonical([{"universe": [{"name": n} for n in names]},
                  [{"oraclePx": "123.000000000000000001"} for _ in names]]))
        response("gmx", "tokens", b"synthetic throttle", status=429, recv=FIXTURE_TIME+10**9,
                 headers=b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 3600\r\n\r\n")
        marker("provider_acquisition_deferred", provider="gmx", detail="synthetic provider-wide cooldown deferral")
        marker("session_end", detail="synthetic controlled stop")
        store.drain()
        fixture_export = export_prefix(store, OUT / "fixture-prefix", OUT / "anchors/fixture-prefix.sha256")
    finally:
        store.close()
    fixture_readback = verify_prefix(OUT / "fixture-prefix", fixture_export["manifest_sha256"])
    cases = {}
    for name, at in (("recent-deferred", FIXTURE_TIME+2*10**9), ("stale", FIXTURE_TIME+7200*10**9), ("future", FIXTURE_TIME-1)):
        view = export_observations(OUT / "fixture-prefix", OUT / "anchors/fixture-prefix.sha256", as_of_ns=str(at), limit=20)
        save("fixture-"+name+".json", view)
        cases[name] = {"as_of_ns": str(at), "health_state": view["health"]["state"],
                       "market_states": view["health"]["market_state_counts"],
                       "gmx_cooldown": view["health"]["providers"][0]["cooldown"]["state"]}
    save("fixture-readback.json", fixture_readback)
    save("observation-validation.json", {
        "format": "setl8-verifier-observation-validation-v1", "new_public_acquisition": False,
        "actual_basis": "previously accepted correction-2 immutable public acquisition; derived export only",
        "actual_manifest_sha256": anchor.read_text().strip(), "actual_as_of_ns": as_of,
        "actual_pages": str(len(pages)), "actual_captures": pages[0]["cutoff"]["through"],
        "actual_launch_observations": str(len(observations)),
        "actual_market_state_counts": pages[0]["health"]["market_state_counts"],
        "actual_provider_time_absent": str(sum(o["sample"]["provider_time_ns"] is None for o in observations)),
        "actual_fixed_query_repeat": "byte_identical", "actual_page_context": "matched",
        "actual_pages_plus_repeat_elapsed_ms": str(actual_elapsed_ms),
        "schema_sha256": digest((ROOT / "schemas/observations-v1.schema.json").read_bytes()),
        "fixture": {"evidence_class": "fixture", "new_store": str(fixture_dir),
                    "export": fixture_export, "readback": fixture_readback, "controlled_clock_cases": cases}})
    print((OUT / "observation-validation.json").read_text())


if __name__ == "__main__":
    main()
