"""Read-only broadcast sector ETF proxies; no changes to Kiwoom subscriptions."""
import datetime as dt
import json
import math
import os
import threading
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

# KIS listing identities verified against its actual 12/22 daily records and
# current quotes. The original 14 ETF feed and 52-stock roster are untouched.
PROXY_ETFS = {
    "IGV": ("AMS", "BAA", "NA"), "CIBR": ("NAS", "BAQ", "ND"),
    "IYZ": ("AMS", "BAA", "NA"), "FDN": ("AMS", "BAA", "NA"),
    "UFO": ("NAS", "BAQ", "ND"), "XRT": ("AMS", "BAA", "NA"),
    "DRIV": ("NAS", "BAQ", "ND"), "AWAY": ("AMS", "BAA", "NA"),
    "VOLT": ("NAS", "BAQ", "ND"),
}
_NY = ZoneInfo("America/New_York")
_LOCK = threading.Lock()
_ROWS = {}
_STARTED = False
_INTERVAL = 60
_MAX_AGE_MS = 180000


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        n = float(str(value).strip().replace(",", ""))
        return n if math.isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _quote_row(symbol, market, payload, baseline, received_at_ms):
    """Match the exact ETF and independent regular close before reporting a rate."""
    if not isinstance(payload, dict) or str(payload.get("rt_cd")) != "0" or not baseline:
        return None
    output = payload.get("output")
    if not isinstance(output, dict):
        return None
    expected = ("R" if market.startswith("BA") else "D") + market + symbol
    if output.get("rsym") != expected:
        return None
    close, date = baseline
    base, last, rate, diff, volume = [_number(output.get(k)) for k in ("base","last","rate","diff","tvol")]
    if None in (base, last, rate, diff, volume) or min(base, last, close) <= 0 or volume < 0:
        return None
    if not math.isclose(base, close, rel_tol=1e-8, abs_tol=.005):
        return None
    calculated = (last / close - 1) * 100
    if not math.isclose(rate, calculated, rel_tol=0, abs_tol=.011):
        return None
    if not math.isclose(abs(diff), abs(last - close), rel_tol=0, abs_tol=.010001):
        return None
    # A zero volume, zero move quote is the actual reported last close; mark
    # that no trade has occurred instead of treating it as a new trade.
    if volume == 0 and not math.isclose(last, close, rel_tol=1e-8, abs_tol=.005):
        return None
    return {
        "symbol": symbol, "price": last, "change_pct": calculated if volume else 0.0,
        "reference_close_date": date, "received_at_ms": received_at_ms,
        "stale": False, "source": "kis:sector-etf", "no_trade": volume == 0,
        "market_session": "proxy_no_trade" if volume == 0 else "proxy_last_quote",
    }


def _market_for(symbol, now):
    standard, daytime, _ = PROXY_ETFS[symbol]
    local = now.astimezone(_NY)
    return daytime if local.hour >= 21 or local.hour < 4 else standard


def _request_price(symbol, market, token, key, secret):
    from backend.kis_night_futures_feed import REST_BASE
    from backend import us_quote_change as close_service
    query = urllib.parse.urlencode({"AUTH":"","EXCD":market,"SYMB":symbol})
    request = urllib.request.Request(
        REST_BASE + "/uapi/overseas-price/v1/quotations/price?" + query,
        headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,
                 "tr_id":"HHDFS00000300","custtype":"P"})
    # Share the existing KIS baseline service request spacing, not its workers.
    with close_service._KIS_READ_LOCK:
        delay = close_service._KIS_NEXT_READ - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        close_service._KIS_NEXT_READ = time.monotonic() + .6
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.load(response)


def refresh():
    from backend.kis_night_futures_feed import get_access_token
    from backend.us_quote_change import _target, _verified_baseline
    key, secret = os.getenv("KIS_APP_KEY","").strip(), os.getenv("KIS_APP_SECRET","").strip()
    if not key or not secret:
        return
    try:
        token = get_access_token(key, secret)
    except (OSError, RuntimeError, ValueError, TypeError):
        return
    for symbol, (_, _, exchange) in PROXY_ETFS.items():
        now = dt.datetime.now(dt.timezone.utc)
        target, exact = _target(now)
        if not exact:
            continue
        try:
            baseline = _verified_baseline(symbol, exchange, target, True)
            if not baseline:
                continue
            market = _market_for(symbol, now)
            data = _request_price(symbol, market, token, key, secret)
            received = dt.datetime.now(dt.timezone.utc)
            # Do not retain a result that straddled a session boundary.
            if _target(received)[0] != target or _market_for(symbol, received) != market:
                continue
            row = _quote_row(symbol, market, data, baseline, int(received.timestamp()*1000))
            if row:
                with _LOCK:
                    _ROWS[symbol] = row
        except (OSError, RuntimeError, ValueError, TypeError, KeyError, OverflowError):
            continue


def snapshot(now=None):
    from backend.us_quote_change import _target
    now = now or dt.datetime.now(dt.timezone.utc)
    target = _target(now)[0].isoformat()
    millis = int(now.timestamp()*1000)
    with _LOCK:
        return [dict(row) for _,row in sorted(_ROWS.items()) if
                row.get("reference_close_date") == target and
                0 <= millis - row["received_at_ms"] <= _MAX_AGE_MS]


def start():
    global _STARTED
    if not os.getenv("KIS_APP_KEY") or not os.getenv("KIS_APP_SECRET"):
        return
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
    def loop():
        while True:
            started = time.monotonic()
            try:
                refresh()
            except Exception as exc:
                print("KIS_BROADCAST_SECTOR_ETF_ERROR=" + type(exc).__name__, flush=True)
            time.sleep(max(5, _INTERVAL - (time.monotonic()-started)))
    threading.Thread(target=loop, name="broadcast-sector-etfs", daemon=True).start()
