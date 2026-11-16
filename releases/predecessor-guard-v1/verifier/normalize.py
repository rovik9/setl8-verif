"""Independently implemented exact parsing. Input bytes always remain in raw storage."""
import re
from .util import strict_json

I128_MAX = 2**127 - 1
I64_MAX = 2**63 - 1
NORMALIZER_VERSION = "setl8-verifier-normalizer-v2"


def uint(value, limit=I128_MAX):
    if type(value) is int:
        n = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{1,78}", value):
        n = int(value)
    else:
        raise ValueError("expected unsigned exact integer")
    if not 0 <= n <= limit:
        raise ValueError("integer out of range")
    return n


def decimal_e18(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,39}(?:\.[0-9]{1,18})?", value):
        raise ValueError("price must be a plain decimal string with <=18 fractional digits")
    a, _, b = value.partition(".")
    n = int(a) * 10**18 + int((b + "0" * 18)[:18])
    if not 0 < n <= I128_MAX:
        raise ValueError("price out of signed i128 range")
    return n


def issue(code, detail="", market=None):
    return {"code": code, "detail": str(detail)[:300], "market_id": market}


def normalize(meta, body, cfg, metadata):
    result = {"normalizer_id": cfg["normalizer_id"], "samples": [], "issues": []}
    issues, samples = result["issues"], result["samples"]
    if meta["kind"] != "response":
        issues.append(issue(meta["kind"], meta.get("detail", "coverage unknown")))
        return result, None
    if meta.get("error") or meta.get("status") != 200:
        issues.append(issue("acquisition_gap", meta.get("error") or "HTTP " + str(meta.get("status"))))
        return result, None
    if meta.get("content_encoding", "identity").lower() not in ("", "identity"):
        issues.append(issue("unsupported_content_encoding"))
        return result, None
    try:
        data = strict_json(body)
    except (ValueError, UnicodeError, RecursionError) as e:
        issues.append(issue("malformed_response", type(e).__name__))
        return result, None
    provider, route = meta["provider"], meta["route"]
    def sample(m, price, provider_ns, instrument, meaning, metadata_ref=None):
        samples.append({
            "market_id": m["market_id"], "symbol": m["symbol"], "feed_id": m["feed_id"],
            "launch_source": m["source"], "provider": provider, "instrument": instrument,
            "price_meaning": meaning, "price_e18": str(price), "currency": "USD",
            "provider_time_ns": None if provider_ns is None else str(provider_ns),
            "source_ns": str(provider_ns) if provider_ns is not None else meta["recv_ns"],
            "recv_ns": meta["recv_ns"],
            "timestamp_basis": "provider_updatedAt_ms" if provider_ns is not None else "local_receive_provider_time_absent",
            "metadata_ref": metadata_ref,
            "independent_equivalent_corroboration": "unavailable",
            "recording_only": True,
        })
        if provider_ns is None:
            issues.append(issue("missing_provider_timestamp", "receive time does not establish freshness", m["market_id"]))
    try:
        if provider == "gmx" and route == "tokens":
            if isinstance(data, dict):
                if set(data) != {"tokens"}:
                    raise ValueError("token metadata wrapper must contain only tokens")
                data = data["tokens"]
            if not isinstance(data, list):
                raise ValueError("token metadata must be an array or an object containing a tokens array")
            selected = {}
            for m in cfg["catalog"]["markets"]:
                if m["source"] != "2":
                    continue
                found = [x for x in data if isinstance(x, dict) and x.get("symbol") == m["symbol"]]
                if len(found) != 1:
                    issues.append(issue("metadata_identity_missing_or_ambiguous", m["symbol"], m["market_id"]))
                    continue
                token = found[0]
                if not isinstance(token.get("address"), str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", token["address"]):
                    raise ValueError("invalid token address")
                selected[m["symbol"]] = {"address": token["address"].lower(), "decimals": uint(token["decimals"], 30)}
            return result, selected
        if provider == "gmx" and route == "tickers":
            if not isinstance(data, list):
                raise ValueError("tickers must be an array")
            for m in cfg["catalog"]["markets"]:
                if m["source"] != "2":
                    continue
                try:
                    if not metadata or m["symbol"] not in metadata["tokens"]:
                        raise ValueError("no prior usable token metadata")
                    token = metadata["tokens"][m["symbol"]]
                    rows = [x for x in data if isinstance(x, dict) and x.get("tokenSymbol") == m["symbol"]]
                    if len(rows) != 1 or str(rows[0].get("tokenAddress", "")).lower() != token["address"]:
                        raise ValueError("ticker instrument identity missing or ambiguous")
                    row = rows[0]
                    low, high = uint(row["minPrice"], 2**256-1), uint(row["maxPrice"], 2**256-1)
                    if high < low or low == 0:
                        raise ValueError("invalid min/max")
                    price = (low + high) * 10**18 // (2 * 10**(30-token["decimals"]))
                    if not 0 < price <= I128_MAX:
                        raise ValueError("price out of signed i128 range")
                    ts = row.get("updatedAt")
                    if type(ts) is not int or not 10**12 <= ts <= I64_MAX // 10**6:
                        issues.append(issue("missing_or_invalid_provider_timestamp", "updatedAt must be Unix milliseconds; timestamp is not a substitute", m["market_id"]))
                        continue
                    sample(m, price, ts * 10**6, "gmx:arbitrum:" + token["address"], "GMX unsigned min/max arithmetic midpoint", metadata["ref"])
                except (ValueError, KeyError, TypeError) as e:
                    issues.append(issue("market_parse_failure", e, m["market_id"]))
        elif provider == "hyperliquid" and route == "xyz_contexts":
            if not isinstance(data, list) or len(data) != 2 or not isinstance(data[0], dict) or not isinstance(data[1], list):
                raise ValueError("expected universe/context pair")
            universe = data[0]["universe"]
            if not isinstance(universe, list) or len(universe) != len(data[1]):
                raise ValueError("universe/context lengths differ")
            names = [x.get("name") if isinstance(x, dict) else None for x in universe]
            for m in cfg["catalog"]["markets"]:
                if m["source"] != "4":
                    continue
                try:
                    if names.count(m["symbol"]) != 1:
                        raise ValueError("exact xyz instrument missing or ambiguous")
                    ctx = data[1][names.index(m["symbol"])]
                    sample(m, decimal_e18(ctx["oraclePx"]), None, "hyperliquid:" + m["symbol"], "HIP-3 xyz oraclePx; not markPx or midPx")
                except (ValueError, KeyError, TypeError) as e:
                    issues.append(issue("market_parse_failure", e, m["market_id"]))
        elif provider == "kraken_context" and route == "spot_ticker":
            if not isinstance(data, dict) or data.get("error") != [] or not isinstance(data.get("result"), dict):
                raise ValueError("Kraken error or invalid response")
            for symbol, pair in (("BTC", "XXBTZUSD"), ("ETH", "XETHZUSD"), ("SOL", "SOLUSD")):
                m = next(x for x in cfg["catalog"]["markets"] if x["symbol"] == symbol)
                try:
                    sample(m, decimal_e18(data["result"][pair]["c"][0]), None, "kraken:spot:" + pair, "last spot trade; contextual only; not launch oracle equivalent")
                except (ValueError, KeyError, TypeError, IndexError) as e:
                    issues.append(issue("market_parse_failure", e, m["market_id"]))
        else:
            raise ValueError("unsupported provider/route")
    except (ValueError, KeyError, TypeError, IndexError) as e:
        # A structurally broken envelope must not retain partially parsed prices.
        samples.clear()
        issues.append(issue("malformed_response", e))
    return result, None
