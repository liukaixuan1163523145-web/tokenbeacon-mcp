"""Read-only access to TokenBeacon and deterministic gateway statistics."""

import json
import re
import time
from datetime import UTC, datetime
from math import ceil
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://tokenbeacon.cc"
LIMIT = 16 * 1024 * 1024
FRESH = 20 * 60
NOTE = (
    "网关耗时来自算力灯塔采集端，含符合预期的 HTTP 401。"
    "不能据此推断模型推理成功率、首字延迟或用户本地网速。"
)


class DataError(ValueError):
    """No trustworthy answer is available."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_json(path, payload=None):
    if path not in ("/data", "/api/mcp"):
        raise ValueError("Unknown endpoint")
    headers = {
        "User-Agent": "tokenbeacon-mcp/0.1.0",
        "Accept": "application/json, text/event-stream",
    }
    body = None
    if payload is not None:
        body = json.dumps(payload, allow_nan=False).encode()
        headers["Content-Type"] = "application/json"
    try:
        req = Request(BASE + path, data=body, headers=headers)
        with build_opener(NoRedirect).open(req, timeout=20) as stream:
            raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise DataError("Response exceeds 16 MiB")
        data = json.loads(raw)
    except HTTPError as exc:
        raise DataError(f"TokenBeacon returned HTTP {exc.code}") from exc
    except (URLError, OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise DataError(
            "No valid JSON from TokenBeacon. Check network and retry."
        ) from exc
    if not isinstance(data, dict):
        raise DataError("Unexpected response")
    return data


def call(name, **params):
    if name not in ("compare_prices", "gateway_status", "claude_code_groups"):
        raise DataError("Unknown query")
    args = {k: v for k, v in params.items() if v is not None}
    packet = request_json(
        "/api/mcp",
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
    )
    result = packet.get("result")
    if (
        packet.get("id") != 1
        or packet.get("jsonrpc") != "2.0"
        or "error" in packet
        or not isinstance(result, dict)
        or result.get("isError")
    ):
        raise DataError("Query rejected. Check the arguments and retry.")
    value = result.get("structuredContent")
    if not isinstance(value, dict) or not isinstance(value.get("items"), list):
        raise DataError("Missing structured results")
    return value


def snapshot(data=None):
    """Whitelist four public sample fields. Never persist quotes, contacts or invites."""
    live = data is None
    if live:
        data = request_json("/data")
    if not isinstance(data, dict) or data.get("fallback"):
        raise DataError("Gateway source unavailable")
    now, sites = data.get("now"), data.get("sites")
    if (
        type(now) is not int
        or not 0 < now < 253402300800
        or not isinstance(sites, dict)
        or not sites
    ):
        raise DataError("Invalid snapshot")
    if live and abs(now - time.time()) > FRESH:
        raise DataError("Stale snapshot or incorrect system time")
    clean = {}
    for key, site in sorted(sites.items()):
        if not re.fullmatch(r"[a-z0-9_-]{1,64}", key) or not isinstance(site, dict):
            raise DataError("Invalid station")
        name, events = site.get("name"), site.get("gateway")
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name) > 160
            or not name.isprintable()
            or not isinstance(events, list)
        ):
            raise DataError(f"Invalid gateway history for {key}")
        records = {}
        for row in events:
            if (
                not isinstance(row, list)
                or len(row) < 4
                or any(type(n) is not int for n in row[:4])
            ):
                raise DataError(f"Invalid sample for {key}")
            ts, ok, ms, code = row[:4]
            if (
                ok not in (0, 1)
                or ms < 0
                or not 0 <= code <= 599
                or (ok and code not in (200, 401))
            ):
                raise DataError(f"Invalid gateway values for {key}")
            if now - 86400 < ts <= now:
                if ts in records and records[ts] != row[:4]:
                    raise DataError(f"Conflicting samples for {key}")
                records[ts] = row[:4]
        clean[key] = {"name": name, "gateway": [records[t] for t in sorted(records)]}
    return {"now": now, "sites": clean}


def percentile(values, pct):
    """Nearest rank over sorted successful samples only."""
    return values[ceil(len(values) * pct / 100) - 1] if values else None


def rank(data, *, limit=10, min_samples=30, sort="uptime"):
    """Compute a report relative to the snapshot timestamp, including exclusions."""
    if not 1 <= limit <= 100 or min_samples < 1 or sort not in ("uptime", "p50", "p95"):
        raise ValueError("Invalid ranking options")
    now = data["now"]
    rows = []
    excluded = []
    for key, site in data["sites"].items():
        events = site["gateway"]
        n = len(events)
        latencies = sorted(r[2] for r in events if r[1])
        last = events[-1] if events else None
        entry = {
            "id": key,
            "name": site["name"],
            "samples": n,
            "ok": len(latencies),
            "uptime_pct": round(100 * len(latencies) / n, 3) if n else None,
            "p50_ms": percentile(latencies, 50),
            "p95_ms": percentile(latencies, 95),
            "last_ts": last[0] if last else None,
            "last_http": last[3] if last else None,
            "url": f"{BASE}/station/{key}",
        }
        if not last:
            reason = "无样本"
        elif now - last[0] > FRESH:
            reason = "样本过期"
        elif not last[1]:
            reason = "最近限流" if last[3] == 429 else "最近异常"
        elif len(latencies) < min_samples:
            reason = "有效样本不足"
        else:
            rows.append(entry)
            continue
        excluded.append(dict(entry, reason=reason))

    def order(r):
        quality = -r["ok"] / r["samples"]
        primary = {"uptime": quality, "p50": r["p50_ms"], "p95": r["p95_ms"]}[sort]
        return primary, quality, r["p95_ms"], r["p50_ms"], -r["samples"], r["id"]

    rows.sort(key=order)
    return {
        "as_of": datetime.fromtimestamp(now, UTC).isoformat(),
        "window_hours": 24,
        "sort": sort,
        "min_samples": min_samples,
        "eligible": len(rows),
        "items": rows[:limit],
        "excluded": excluded,
        "note": NOTE,
        "source": BASE + "/data",
    }


def shortlist(model, input, output, cache_percent, min_uptime=99, limit=5):
    """Join by stable station ID. Never impute missing monitoring data."""
    quotes = call(
        "compare_prices",
        model=model,
        input=input,
        output=output,
        cache_percent=cache_percent,
    )
    report = rank(snapshot(), limit=100)
    metrics = {
        r["id"]: r
        for r in report["items"]
        if 100 * r["ok"] / r["samples"] >= min_uptime
    }
    offers = [
        dict(quote, gateway=metrics[quote["station"]])
        for quote in quotes["items"]
        if quote.get("station") in metrics
    ]
    offers.sort(key=lambda q: (q["totalCny"], q["gateway"]["p95_ms"], q["station"]))
    return {
        "items": offers[:limit],
        "matches": len(offers),
        "min_uptime_pct": min_uptime,
        "tokens": quotes.get("tokens"),
        "price_sampled_at": quotes.get("sampledAt"),
        "gateway_as_of": report["as_of"],
        "quotes_checked": len(quotes["items"]),
        "note": quotes.get("note", "")
        + " 每站至少 30 次正常样本，排除过期和最近异常。"
        + NOTE,
    }
