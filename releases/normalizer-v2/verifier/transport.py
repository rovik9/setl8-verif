"""Public-only curl transport with parent-enforced deadlines and bounded pipes."""
import base64
import os
import selectors
import shutil
import subprocess
import time
from .util import canonical

ROUTES = {
    "gmx": [("tokens", "GET", "https://arbitrum-api.gmxinfra.io/tokens", b""),
            ("tickers", "GET", "https://arbitrum-api.gmxinfra.io/prices/tickers", b"")],
    "hyperliquid": [("xyz_contexts", "POST", "https://api.hyperliquid.xyz/info", canonical({"type": "metaAndAssetCtxs", "dex": "xyz"}))],
    "kraken_context": [("spot_ticker", "GET", "https://api.kraken.com/0/public/Ticker?pair=XBTUSD,ETHUSD,SOLUSD", b"")],
}


def fetch(route, cfg, stop, *, fixture_url=None):
    name, method, endpoint, request = route
    if fixture_url is not None:
        from urllib.parse import urlsplit
        url = urlsplit(fixture_url)
        if cfg["evidence_class"] != "fixture" or url.scheme != "http" or url.hostname != "127.0.0.1" or url.port in (55438, 8788) or url.username or url.password:
            raise ValueError("fixture transport is loopback-only and fixture-labeled")
        endpoint = fixture_url
    curl = cfg.get("curl_executable") or shutil.which("curl")
    if not curl:
        raise ValueError("curl is required")
    # -q must be first: do not load a user's .curlrc, credentials, proxies or custom CA overrides.
    header_read, header_write = os.pipe()
    cmd = [curl, "-q", "--silent", "--show-error", "--dump-header", "/dev/fd/" + str(header_write), "--http1.1", "--noproxy", "*",
           "--proto", "=http" if fixture_url else "=https", "--max-redirs", "0",
           "--max-time", str(cfg["request_timeout_ms"]/1000), "--connect-timeout", str(cfg["connect_timeout_ms"]/1000),
           "--header", "Accept-Encoding: identity", "--header", "Accept: application/json",
           "--user-agent", "setl8-verifier/0.1.0", "--request", method]
    if request:
        cmd += ["--header", "Content-Type: application/json", "--data-binary", request.decode()]
    cmd += [endpoint]
    start, mono = time.time_ns(), time.monotonic_ns()
    output, stderr, raw_headers = bytearray(), bytearray(), bytearray()
    env = {k:v for k,v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TMPDIR", "LANG")}
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, pass_fds=(header_write,))
    except BaseException:
        os.close(header_read)
        raise
    finally:
        os.close(header_write)
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
    sel.register(header_read, selectors.EVENT_READ, "headers")
    error = None
    first_byte = None
    try:
        while sel.get_map():
            if stop.is_set() or time.monotonic_ns() - mono > cfg["request_timeout_ms"] * 10**6 + 200_000_000:
                error = "shutdown_interrupted" if stop.is_set() else "request_deadline"
                proc.kill()
                break
            for key, _ in sel.select(0.05):
                chunk = os.read(key.fd, 65536)
                if not chunk:
                    sel.unregister(key.fileobj)
                    continue
                if first_byte is None and key.data != "err":
                    first_byte = time.time_ns()
                target, bound = {"out": (output, cfg["max_body_bytes"]), "err": (stderr, 4096), "headers": (raw_headers, 131072)}[key.data]
                remaining = max(0, bound-len(target))
                target.extend(chunk[:remaining])
                if key.data != "err" and len(chunk) > remaining:
                    error = "response_size_limit" if key.data == "out" else "header_size_limit"
                    proc.kill()
                    break
            if error:
                break
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            error = error or "process_exit_deadline"
            proc.kill()
            proc.wait(timeout=1)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=1)
        sel.close()
        proc.stdout.close()
        proc.stderr.close()
        os.close(header_read)
    recv, elapsed = time.time_ns(), time.monotonic_ns() - mono
    body, headers = bytes(output), bytes(raw_headers)
    # Preserve all exact header blocks (including 1xx/trailers), and read only the
    # final status-bearing block for operational metadata. Body is a separate pipe.
    blocks = [x for x in headers.split(b"\r\n\r\n") if x.startswith(b"HTTP/")]
    final_headers = blocks[-1] if blocks else b""
    if proc.returncode:
        error = error or "curl_exit_" + str(proc.returncode)
    status, encoding, retry_after = None, "identity", None
    try:
        if not final_headers or b"\r\n\r\n" not in headers:
            raise ValueError("missing or oversize HTTP headers")
        status = int(final_headers.split(b"\r\n", 1)[0].split()[1])
        for line in final_headers.split(b"\r\n")[1:]:
            k, _, v = line.partition(b":")
            if k.lower() == b"content-encoding":
                encoding = v.strip().decode("ascii", "replace")
            if k.lower() == b"retry-after":
                retry_after = v.strip().decode("ascii", "replace")[:100]
    except (ValueError, IndexError):
        error = error or "invalid_http_headers"
    return {"kind": "response", "route": name, "endpoint": endpoint, "method": method,
            "request_headers": {"Accept-Encoding": "identity", "Accept": "application/json", "User-Agent": "setl8-verifier/0.1.0", **({"Content-Type": "application/json"} if request else {})},
            "request_body_base64": base64.b64encode(request).decode(), "status": status,
            "start_ns": str(start), "recv_ns": str(recv), "first_byte_ns": None if first_byte is None else str(first_byte),
            "elapsed_monotonic_ns": str(elapsed), "error": error, "stderr": stderr.decode("utf-8", "replace"),
            "content_encoding": encoding, "retry_after": retry_after,
            "body_complete": error is None, "transport": "https_http1_entity_bytes" if not fixture_url else "fixture_http",
            "transport_implementation": "curl-separate-pipes-v1",
            "curl_executable": os.path.realpath(curl), "network_route": "direct",
            "tls_verified_by": "curl_default_trust" if not fixture_url else None}, body, headers
