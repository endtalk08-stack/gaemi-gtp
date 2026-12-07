"""Independent read-only KIS SOX / US 10-year snapshots; no order APIs."""
import datetime as dt
import json
import math
import os
import threading
import time
import urllib.parse
import urllib.request

from backend.kis_night_futures_feed import REST_BASE, get_access_token

SYMBOLS = {"sox": ("N", "SOX"), "us-10y": ("I", "Y0202")}
_cache = {}
_lock = threading.Lock()


def number(value):
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def normalize(data, indicator, now=None):
    if data.get("rt_cd") != "0":
        raise ValueError("kis_quote_rejected")
    output = data.get("output1") or {}
    if output.get("stck_shrn_iscd", "").strip() != SYMBOLS[indicator][1]:
        raise ValueError("kis_symbol_mismatch")
    price = number(output.get("ovrs_nmix_prpr"))
    if price is None or price <= 0:
        raise ValueError("kis_quote_empty")
    today = (now or dt.datetime.now(dt.timezone.utc)).date()
    rows = []
    for row in data.get("output2") or []:
        try:
            day = dt.datetime.strptime(row.get("stck_bsop_date", ""), "%Y%m%d").date()
        except (ValueError, TypeError):
            continue
        close = number(row.get("ovrs_nmix_prpr", row.get("ovrs_nmix_clpr")))
        if close is not None and close > 0 and day <= today:
            rows.append({"date": day.isoformat(), "value": close})
    rows = sorted({r["date"]: r for r in rows}.values(), key=lambda r: r["date"])[-30:]
    if not rows or (today - dt.date.fromisoformat(rows[-1]["date"])).days > 7:
        raise ValueError("kis_history_unavailable")
    return {"ok": True, "indicator": indicator, "source": "KIS", "price": price,
            "change_pct": number(output.get("prdy_ctrt")), "as_of": rows[-1]["date"],
            "rows": rows, "stale": False, "retrieved_at": (now or dt.datetime.now(dt.timezone.utc)).isoformat()}


def snapshot(indicator, opener=urllib.request.urlopen):
    if indicator not in SYMBOLS:
        return {"ok": False, "error": "invalid_indicator"}
    with _lock:
        cached = _cache.get(indicator)
        if cached and time.monotonic() - cached[0] < 60:
            return dict(cached[1])
        try:
            key, secret = os.getenv("KIS_APP_KEY", "").strip(), os.getenv("KIS_APP_SECRET", "").strip()
            if not key or not secret:
                raise ValueError("kis_credentials_missing")
            token = get_access_token(key, secret)
            market, symbol = SYMBOLS[indicator]
            today = dt.datetime.now(dt.timezone.utc).date()
            params = {"FID_COND_MRKT_DIV_CODE": market, "FID_INPUT_ISCD": symbol,
                      "FID_INPUT_DATE_1": (today - dt.timedelta(days=55)).strftime("%Y%m%d"),
                      "FID_INPUT_DATE_2": today.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "D"}
            request = urllib.request.Request(REST_BASE + "/uapi/overseas-price/v1/quotations/inquire-daily-chartprice?" + urllib.parse.urlencode(params),
                headers={"authorization": "Bearer " + token, "appkey": key, "appsecret": secret,
                         "tr_id": "FHKST03030100", "custtype": "P"})
            with opener(request, timeout=5) as response:
                result = normalize(json.load(response), indicator)
        except Exception:
            result = dict(cached[1], stale=True) if cached and cached[1].get("ok") else {"ok": False, "error": "kis_indicator_unavailable"}
        _cache[indicator] = (time.monotonic(), result)
        return result
