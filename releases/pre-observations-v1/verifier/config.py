from pathlib import Path
from .util import canonical, digest, safe_path, strict_json
from .normalize import NORMALIZER_VERSION

ROOT = Path(__file__).resolve().parent.parent
LAUNCH_HASH = "a498c609e06a9980ef890f9e1cb1a0ad73c7974e8fe63f08bfe51e9cd15a3b1e"
CATALOG_HASH = "b4f4a144eeeb018fcbc38b488eb1df19c4d57a81a8577844f3973c73ac6ac18c"
DEFAULTS = {
    "format": "setl8-verifier-config-v2",
    "data_dir": str(ROOT / "data" / "verifier-correction-1"),
    "cooldown_policy": "provider-retry-after-v1",
    "minimum_cooldown_ms": 1000,
    "missing_retry_after_ms": 60000,
    "network_route": "direct",
    "curl_executable": "/usr/bin/curl",
    "normalizer_version": NORMALIZER_VERSION,
    "evidence_class": "actual_public_acquisition",
    "host_failure_domain": "local-laptop-unverified",
    "network_provider": "local-network-unverified",
    "interval_ms": 5000,
    "request_timeout_ms": 8000,
    "connect_timeout_ms": 3000,
    "max_body_bytes": 2 * 1024 * 1024,
    "max_attempts": 2,
    "retry_base_ms": 1000,
    "retry_cap_ms": 10000,
    "db_timeout_ms": 1500,
    "max_db_bytes": 256 * 1024 * 1024,
    "min_free_bytes": 32 * 1024 * 1024,
    "max_captures": 20000,
    "normalize_batch": 32,
    "providers": ["gmx", "hyperliquid", "kraken_context"],
}
BOUNDS = {
    "interval_ms": (1000, 300000), "request_timeout_ms": (100, 30000),
    "connect_timeout_ms": (100, 30000), "max_body_bytes": (256, 8 * 1024 * 1024),
    "max_attempts": (1, 4), "retry_base_ms": (10, 10000), "retry_cap_ms": (10, 60000),
    "db_timeout_ms": (50, 5000), "max_db_bytes": (1024 * 1024, 8 * 1024**3),
    "minimum_cooldown_ms": (1000, 60000), "missing_retry_after_ms": (60000, 3600000),
    "min_free_bytes": (0, 1024**3), "max_captures": (10, 100000), "normalize_batch": (1, 100),
}


def load(path):
    raw = strict_json(Path(path).read_bytes())
    if not isinstance(raw, dict) or set(raw) - set(DEFAULTS):
        raise ValueError("unknown configuration field")
    cfg = DEFAULTS | raw
    if cfg["format"] != DEFAULTS["format"]:
        raise ValueError("unsupported configuration")
    if cfg["cooldown_policy"] != "provider-retry-after-v1" or cfg["network_route"] != "direct":
        raise ValueError("unsupported cooldown/network policy; no implicit proxy or provider fallback")
    if cfg["normalizer_version"] != NORMALIZER_VERSION:
        raise ValueError("normalizer version unavailable; use its matching frozen source")
    if not isinstance(cfg["curl_executable"], str) or not Path(cfg["curl_executable"]).is_absolute():
        raise ValueError("curl_executable must be an explicit absolute executable path")
    for k, (lo, hi) in BOUNDS.items():
        if type(cfg[k]) is not int or not lo <= cfg[k] <= hi:
            raise ValueError("configuration bound: " + k)
    if cfg["connect_timeout_ms"] > cfg["request_timeout_ms"] or cfg["retry_cap_ms"] < cfg["retry_base_ms"]:
        raise ValueError("inconsistent request/retry bounds")
    if cfg["evidence_class"] not in ("fixture", "actual_public_acquisition"):
        raise ValueError("unsupported evidence class")
    for k in ("host_failure_domain", "network_provider"):
        if not isinstance(cfg[k], str) or not 1 <= len(cfg[k]) <= 160:
            raise ValueError("missing deployment boundary")
    if not isinstance(cfg["providers"], list) or not cfg["providers"] or len(set(cfg["providers"])) != len(cfg["providers"]) or set(cfg["providers"]) - {"gmx", "hyperliquid", "kraken_context"}:
        raise ValueError("unsupported provider")
    if not isinstance(cfg["data_dir"], str) or not Path(cfg["data_dir"]).is_absolute():
        raise ValueError("data_dir must be absolute")
    cfg["data_dir"] = str(safe_path(cfg["data_dir"]))
    catalog_bytes = (ROOT / "config/markets.json").read_bytes()
    if digest(catalog_bytes) != CATALOG_HASH:
        raise ValueError("launch identity catalog changed without review")
    catalog = strict_json(catalog_bytes)
    if catalog["launch_sha256"] != LAUNCH_HASH or len(catalog["markets"]) != 21:
        raise ValueError("unreviewed launch identity catalog")
    cfg["catalog"] = catalog
    cfg["normalizer_id"] = normalizer_identity()
    return cfg


def normalizer_identity():
    return NORMALIZER_VERSION + ":" + digest((ROOT / "verifier/normalize.py").read_bytes())


def identity(cfg):
    return digest(canonical({k: v for k, v in cfg.items() if k != "data_dir"}))
