"""Conservative, deterministic provider-wide Retry-After decisions."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
import time
from .util import digest, strict_json

POLICY = "provider-retry-after-v1"
MAX_NS = 2**63 - 1
PROVIDERS = frozenset(("gmx", "hyperliquid", "kraken_context"))
DATE_PATTERNS = (
    r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), [0-9]{2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2} GMT",
    r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), [0-9]{2}-(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} GMT",
    r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (?: [1-9]|[0-9]{2}) [0-9]{2}:[0-9]{2}:[0-9]{2} [0-9]{4}",
)


class SystemClock:
    def wall_ns(self):
        return time.time_ns()

    def monotonic(self):
        return time.monotonic()

    def wait(self, stop, seconds):
        return stop.wait(max(0, seconds))


def http_date_ns(value, observed_ns):
    if not any(re.fullmatch(p, value) for p in DATE_PATTERNS):
        raise ValueError("not a supported HTTP-date")
    parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)  # asctime is defined as GMT by HTTP
    if "-" in value:
        reference = datetime.fromtimestamp(observed_ns // 10**9, timezone.utc)
        year = reference.year // 100 * 100 + parsed.year % 100
        parsed = parsed.replace(year=year)
        try:
            boundary = reference.replace(year=reference.year+50)
        except ValueError:  # February 29 in a non-leap boundary year
            boundary = reference.replace(year=reference.year+50, day=28)
        if parsed > boundary:
            parsed = parsed.replace(year=year-100)
    # Inconsistent weekdays and out-of-range dates are unsafe rather than guessed.
    if value[:3] != ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[parsed.weekday()]:
        raise ValueError("HTTP-date weekday mismatch")
    delta = parsed - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10**9


def retry_after_fields(headers):
    parts = headers.split(b"\r\n\r\n")
    blocks = [(i,b) for i,b in enumerate(parts) if b.startswith(b"HTTP/")]
    if not blocks:
        return [], False
    index, block = blocks[-1]
    values, unsafe, previous_retry = [], index == len(parts)-1, False
    for line in block.split(b"\r\n")[1:]:
        if line.startswith((b" ", b"\t")):
            unsafe = unsafe or previous_retry
            continue
        key, colon, value = line.partition(b":")
        previous_retry = bool(colon and key.lower() == b"retry-after")
        if previous_retry:
            values.append(value)
    return values, unsafe


def parse_cooldown(meta, headers, cfg):
    """Pure decision: no clock/environment reads, including during archive replay."""
    provider = meta.get("provider")
    if provider not in PROVIDERS:
        raise ValueError("unknown provider cooldown scope")
    values, unsafe = retry_after_fields(headers)
    if not values and meta.get("status") not in (403, 429):
        return None
    observed = int(meta["recv_ns"])
    minimum = observed + cfg["minimum_cooldown_ms"] * 10**6
    decision = {"policy": POLICY, "scope": "provider", "provider": provider,
                "observed_ns": str(observed), "until_ns": None, "state": "blocked_manual_review",
                "basis": "receive_wall_clock_UTC_with_session_monotonic_floor",
                "headers_sha256": digest(headers), "raw_value_count": str(len(values)),
                "raw_values": [{"sha256": digest(v), "byte_count": str(len(v)),
                                "preview": v[:120].decode("ascii", "backslashreplace"),
                                "preview_truncated": len(v) > 120} for v in values[:8]],
                "raw_values_omitted": str(max(0, len(values)-8))}
    if not 0 <= observed <= MAX_NS or minimum > MAX_NS:
        decision["reason"] = "unsafe_receive_clock"
        return decision
    if unsafe or len(values) > 8 or meta.get("error") == "header_size_limit":
        decision["reason"] = "ambiguous_or_incomplete_retry_after"
        return decision
    if not values:
        if meta.get("status") == 403:
            decision["reason"] = "access_denied_without_retry_after"
            return decision
        fallback = observed + cfg["missing_retry_after_ms"] * 10**6
        if fallback > MAX_NS:
            decision["reason"] = "unsafe_receive_clock"
            return decision
        decision.update(state="deferred", reason="throttle_without_retry_after_conservative_default",
                        until_ns=str(fallback), parsed_forms=[])
        return decision
    deadlines, forms = [], []
    for raw in values:
        value = raw.strip(b" \t")
        if value and all(48 <= ch <= 57 for ch in value):
            significant = value.lstrip(b"0") or b"0"
            # Never convert an unbounded decimal to int, float or a short default.
            if len(significant) > 18:
                decision["reason"] = "delay_exceeds_representable_deadline"
                return decision
            seconds = int(significant)
            if seconds > (MAX_NS-observed)//10**9:
                decision["reason"] = "delay_exceeds_representable_deadline"
                return decision
            deadlines.append(observed + seconds * 10**9)
            forms.append("delay-seconds")
        else:
            try:
                deadline = http_date_ns(value.decode("ascii"), observed)
                if deadline > MAX_NS:
                    raise ValueError("date exceeds representable deadline")
            except (ValueError, OverflowError, UnicodeError, TypeError):
                decision["reason"] = "unsafe_retry_after_value"
                return decision
            deadlines.append(deadline)
            forms.append("HTTP-date")
    requested = max(deadlines)
    decision.update(state="deferred", until_ns=str(max(minimum, requested)), requested_until_ns=str(requested),
                    parsed_forms=forms, reason="minimum_floor_for_past_or_zero" if requested < minimum else "retry_after")
    return decision


class ProviderGate:
    def __init__(self, store, clock):
        self.store, self.clock, self.floors = store, clock, {}

    def deferred(self, provider):
        row = self.store.db.execute("SELECT trigger_seq,decision FROM provider_cooldowns WHERE provider=?", (provider,)).fetchone()
        if not row:
            return None
        trigger, decision = row[0], strict_json(row[1])
        raw = self.store.get(trigger)
        if strict_json(raw["envelope"]).get("cooldown_decision") != decision:
            raise ValueError("cooldown projection does not match retained raw evidence")
        now, mono = self.clock.wall_ns(), self.clock.monotonic()
        if decision["state"] == "blocked_manual_review":
            reason = decision["reason"]
        elif now < int(decision["observed_ns"]):
            reason = "receive_clock_regressed"
        else:
            until = int(decision["until_ns"])
            if provider not in self.floors or self.floors[provider][0] != trigger:
                self.floors[provider] = (trigger, mono + max(0, until-now)/10**9)
            floor = self.floors[provider][1]
            if now >= until and mono >= floor:
                return None
            reason = "provider_cooldown_active"
        return {"cooldown_trigger_seq": str(trigger), "cooldown_decision": decision, "defer_reason": reason,
                "deferred_at_ns": str(now), "scope": "provider", "provider": provider}
