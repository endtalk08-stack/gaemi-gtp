"""Validated regular-session close change for the shared US live quote feed."""
import datetime as dt
import json
import math
import os
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

_NY = ZoneInfo("America/New_York")
_LOCK = threading.Lock()
_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="us-close-baseline")
_CACHE = {}
_OFFICIAL_CACHE = {}
_KIWOOM_CLOSE_CACHE = {}
_REGULAR_CLOSE_CACHE = {}
_KIS_READ_LOCK = threading.Lock()
_KIS_NEXT_READ = 0.0
_KIS_RETRY = {}


def _is_trading_day(day):
    if day.weekday() >= 5:
        return False
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        return not _is_us_market_holiday(day)
    except Exception:
        return True


def _previous_trading_day(day):
    day -= dt.timedelta(days=1)
    while not _is_trading_day(day):
        day -= dt.timedelta(days=1)
    return day


def next_session_open(day):
    """Return the next 21:00 ET overnight-session opening."""
    next_day = day + dt.timedelta(days=1)
    while not _is_trading_day(next_day):
        next_day += dt.timedelta(days=1)
    start_day = next_day - dt.timedelta(days=1)
    return dt.datetime.combine(start_day, dt.time(21), _NY)


def _session_open(now):
    local = now.astimezone(_NY)
    minute = local.hour * 60 + local.minute
    if 20 * 60 <= minute < 21 * 60:
        return False
    session_day = local.date() + dt.timedelta(days=1) if minute >= 21 * 60 else local.date()
    return _is_trading_day(session_day)


def _completed_session(now):
    local = now.astimezone(_NY)
    if _is_trading_day(local.date()) and local.time() >= dt.time(20):
        return local.date()
    return _previous_trading_day(local.date())


def _target(now):
    # The 21:00 ET overnight window belongs to the following trading date.
    local = now.astimezone(_NY)
    if _session_open(now):
        session = local.date() + dt.timedelta(days=1) if local.hour >= 21 else local.date()
    else:
        session = _completed_session(now)
    return _previous_trading_day(session), True


def _after_hours_close(symbol, day):
    """Use only the dated last trade captured by the existing Kiwoom feed."""
    from backend.kiwoom_us_top20_api import _read_after_hours_trade

    return _read_after_hours_trade(symbol, day.isoformat())


def _lookup(symbol, exchange, target, exact):
    """Read raw (unadjusted) daily close, never Kiwoom's mismatched daily field.

    Yahoo chart is already used by the project for US price history. The
    2026-11-20 QQQ and NVDA closes matched independent historical records.
    """
    yahoo_symbol = {"BRKB": "BRK-B", "BRKA": "BRK-A"}.get(symbol, symbol.replace(".", "-"))
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(yahoo_symbol, safe="") + "?range=10d&interval=1d")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as response:
            payload = json.load(response)
        if payload.get("chart", {}).get("error") is not None:
            return None
        results = payload.get("chart", {}).get("result")
        if not isinstance(results, list) or len(results) != 1:
            return None
        data = results[0]
        meta = data.get("meta", {})
        if (meta.get("symbol") != yahoo_symbol or meta.get("currency") != "USD"
                or meta.get("exchangeTimezoneName") != "America/New_York"):
            return None
        timestamps = data.get("timestamp")
        closes = data.get("indicators", {}).get("quote", [{}])[0].get("close")
        if not isinstance(timestamps, list) or not isinstance(closes, list) or len(timestamps) != len(closes):
            return None
        candidates = []
        for timestamp, close in zip(timestamps, closes):
            if type(timestamp) not in (int, float) or type(close) not in (int, float):
                continue
            day = dt.datetime.fromtimestamp(timestamp, _NY).date()
            if (target - dt.timedelta(days=7) <= day <= target and
                    day.weekday() < 5 and math.isfinite(close) and 0 < close < 10000000):
                candidates.append((day, close))
        if not candidates:
            return None
        day, close = max(candidates)
        if exact and day != target:
            return None
        return float(close), day.isoformat()
    except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        return None


def _kis_daily_close_row(payload, target):
    """Validate the exact unadjusted historical daily close, not a current tick."""
    if not isinstance(payload, dict) or str(payload.get("rt_cd")) != "0":
        return None
    rows = payload.get("output2")
    if not isinstance(rows, list):
        return None
    exact = [row for row in rows if isinstance(row, dict)
             and str(row.get("xymd")) == target.strftime("%Y%m%d")]
    if len(exact) != 1:
        return None
    row = exact[0]
    try:
        close, low, high = (float(row[k]) for k in ("clos", "low", "high"))
        if (not all(math.isfinite(v) for v in (close, low, high))
                or not 0 < low <= close <= high < 10000000):
            return None
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return close, target.isoformat()


def _lookup_kis_regular_close(symbol, exchange, target):
    """Fallback only for a final dated regular close from KIS daily history.

    Production 2026-12-23: QQQ, NVDA, SOXX, XLK and MSFT all matched the
    KIS day-session quote's previous regular close exactly. Keep the
    existing Kiwoom live trade price and never use KIS live prices here.
    """
    global _KIS_NEXT_READ
    # Kiwoom groups NYSE Arca (industry ETFs) as NY whereas KIS uses AMS.
    arca_etfs = {"SPY", "DIA", "XBI", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK",
                 "XLP", "XLRE", "XLU", "XLV", "XLY"}
    excd = ("AMS" if exchange == "NY" and symbol in arca_etfs
            else {"NY": "NYS", "ND": "NAS", "NA": "AMS"}.get(exchange))
    if excd is None or not _regular_close_final(target):
        return None
    api_symbol = {"BRKB": "BRK/B", "BRKA": "BRK/A"}.get(symbol, symbol)
    if not isinstance(api_symbol, str) or not api_symbol or len(api_symbol) > 20:
        return None
    key = os.environ.get("KIS_APP_KEY", "").strip()
    secret = os.environ.get("KIS_APP_SECRET", "").strip()
    if not key or not secret:
        return None
    retry_key = symbol, exchange, target
    # Limit the new historical endpoint to two calls per second at most.
    # The existing six-worker baseline pool keeps quote publication asynchronous.
    with _KIS_READ_LOCK:
        if time.monotonic() < _KIS_RETRY.get(retry_key, 0):
            return None
        if len(_KIS_RETRY) >= 512:
            _KIS_RETRY.pop(next(iter(_KIS_RETRY)))
        _KIS_RETRY[retry_key] = time.monotonic() + 300
        try:
            from backend.kis_night_futures_feed import REST_BASE, get_access_token
            token = get_access_token(key, secret)
            wait = _KIS_NEXT_READ - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            query = urllib.parse.urlencode({"AUTH": "", "EXCD": excd, "SYMB": api_symbol,
                                             "GUBN": "0", "BYMD": target.strftime("%Y%m%d"), "MODP": "0"})
            request = urllib.request.Request(
                REST_BASE + "/uapi/overseas-price/v1/quotations/dailyprice?" + query,
                headers={"authorization": "Bearer " + token, "appkey": key, "appsecret": secret,
                         "tr_id": "HHDFS76240000", "custtype": "P"})
            _KIS_NEXT_READ = time.monotonic() + 0.6
            with urllib.request.urlopen(request, timeout=8) as response:
                payload = json.load(response)
            identity = str((payload.get("output1") or {}).get("rsym", "")) if isinstance(payload, dict) else ""
            if identity != "D" + excd + api_symbol:
                return None
            result = _kis_daily_close_row(payload, target)
            if result is not None:
                print("KIS_US_REGULAR_CLOSE_OK symbol=" + symbol + " date=" + target.isoformat(), flush=True)
            return result
        except (OSError, RuntimeError, ValueError, TypeError, ImportError, KeyError):
            return None


def _kiwoom_daily_close(symbol, exchange, day):
    """Cache only positive, exactly dated Kiwoom closing records."""
    if exchange not in ("NY", "ND", "NA"):
        return None
    key = symbol, exchange, day
    with _LOCK:
        cached = _KIWOOM_CLOSE_CACHE.get(key)
    if cached is not None:
        return cached
    from backend.providers.kiwoom_us_quotes import fetch_us_close
    try:
        row = fetch_us_close(symbol, exchange, day)
        if not row or row.get("session_date") != day.isoformat():
            return None
        close = row.get("close")
        if type(close) not in (int, float) or not 0 < close < 10000000:
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    with _LOCK:
        if len(_KIWOOM_CLOSE_CACHE) >= 512:
            _KIWOOM_CLOSE_CACHE.pop(next(iter(_KIWOOM_CLOSE_CACHE)))
        return _KIWOOM_CLOSE_CACHE.setdefault(key, row)


def _regular_close_final(target, now=None):
    """A dated daily close is final once that NY session's 16:00 close has settled."""
    local = (now or dt.datetime.now(dt.timezone.utc)).astimezone(_NY)
    return target < local.date() or (target == local.date() and local.time() >= dt.time(16, 30))



def _fe_number(value):
    """Read Kiwoom's optional price/direction prefix, never NaN or an empty field."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(str(value).strip().replace(",", "").replace("−", "-"))
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _fe_signed(value, direction):
    number = _fe_number(value)
    if number is None:
        return None
    raw = str(value).strip().replace("−", "-")
    if (number < 0 and direction > 0) or (number > 0 and raw.startswith("+") and direction < 0):
        return None
    if direction == 0 and number != 0:
        return None
    return abs(number) * direction


def observe_kiwoom_fe_reference(symbol, exchange, price, fields, *, now=None):
    """Cache the exact previous regular close only from a verified day-session FE.

    Kiwoom's 2026-12-07 FE update introduced business date (50001),
    market session (290=3), regular close (50900) and its change fields
    (50901–50903). In the 21:00–04:00 ET day session, that close must
    belong to the previous trading day. After the regular session ends,
    50900 may refer to the *same* day's close, and must not replace our
    prior-trading-day denominator. Invalid or missing fields retain the
    existing Yahoo regular-close lookup; never use the generic FE rate.
    Return a bounded diagnostic label, not any raw field values.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    local = now.astimezone(_NY)
    if (not _session_open(now) or not (local.hour >= 21 or local.hour < 4)
            or str(fields.get("290", "")).strip() not in ("3", "03")):
        return "not_day_session"
    session = local.date() + dt.timedelta(days=1) if local.hour >= 21 else local.date()
    if str(fields.get("50001", "")).strip() not in (session.strftime("%Y%m%d"), session.isoformat()):
        return "business_date_mismatch"
    close = _fe_number(fields.get("50900"))
    if close is None or not 0 < abs(close) < 10000000:
        return "missing_close"
    close = abs(close)
    if type(price) not in (int, float) or not math.isfinite(price) or not 0 < price < 10000000:
        return "invalid_price"
    sign = {"1": 1, "2": 1, "3": 0, "4": -1, "5": -1,
            "+": 1, "-": -1, "−": -1, "0": 0}.get(str(fields.get("50901", "")).strip())
    if sign is None:
        return "missing_sign"
    rate = _fe_signed(fields.get("50903"), sign)
    if rate is None or not -100 < rate < 100000:
        return "missing_rate"
    implied = (price / close - 1) * 100
    # Kiwoom publishes the percentage rounded/truncated to two decimals.
    if not math.isclose(rate, implied, rel_tol=0, abs_tol=0.011):
        return "rate_mismatch"
    raw_diff = fields.get("50902")
    if raw_diff is not None and str(raw_diff).strip():
        diff = _fe_signed(raw_diff, sign)
        if diff is None or not math.isclose(diff, price - close, rel_tol=0, abs_tol=0.010001):
            return "difference_mismatch"
    target, exact = _target(now)
    if not exact or not _regular_close_final(target, now) or exchange not in ("NY", "ND", "NA"):
        return "unverified_target"
    key = symbol, target
    with _LOCK:
        cached = _REGULAR_CLOSE_CACHE.get(key)
        if cached is not None:
            if not math.isclose(cached[0], close, rel_tol=1e-8, abs_tol=0.005):
                return "close_conflict"
            return "confirmed"
        if len(_REGULAR_CLOSE_CACHE) >= 1024:
            _REGULAR_CLOSE_CACHE.pop(next(iter(_REGULAR_CLOSE_CACHE)))
        _REGULAR_CLOSE_CACHE[key] = (close, target.isoformat())
    return "accepted"

def _verified_baseline(symbol, exchange, target, exact):
    """Return the regular-session (16:00 ET) close for exactly ``target``.

    Kiwoom usa20590's dated ``cur_prc`` is not used here: on 2026-12-17 the
    baseline it produced matched the last after-hours trade to the decimal
    (QQQ 662.56, MU 802.94) instead of the regular close (QQQ 667.39,
    MU 859.81), so every live percentage was measured from the 20:00 ET price.
    The Yahoo daily candle close is the regular-session close; on 2026-12-18
    it reproduced Kiwoom's own live rate for QQQ, NVDA, MU, SOXX, XLK and others.
    The verified day-session FE regular close is also cached when available.
    When Yahoo has no final close, cross-checkable KIS historical daily data\n    may provide that same exact regular close. Unverified values remain blank.
    """
    key = symbol, target
    with _LOCK:
        cached = _REGULAR_CLOSE_CACHE.get(key)
    if cached is not None:
        return cached
    row = _lookup(symbol, exchange, target, True)
    if row is None:
        row = _lookup_kis_regular_close(symbol, exchange, target)
    if row is None:
        return None
    result = (row[0], target.isoformat())
    if _regular_close_final(target):
        with _LOCK:
            if len(_REGULAR_CLOSE_CACHE) >= 1024:
                _REGULAR_CLOSE_CACHE.pop(next(iter(_REGULAR_CLOSE_CACHE)))
            # A verified FE observation may have completed during this lookup.
            result = _REGULAR_CLOSE_CACHE.setdefault(key, result)
    return result


def after_hours_close_summary(symbol, day, *, exchange=None):
    previous_day = _previous_trading_day(day)
    price = _after_hours_close(symbol, day)
    if price is None:
        row = _kiwoom_daily_close(symbol, exchange, day)
        if row is None:
            return None
        price = row["close"]
        previous = _verified_baseline(symbol, exchange, previous_day, True)
        change = (price / previous[0] - 1) * 100 if previous is not None else None
        return price, change, previous_day.isoformat() if previous is not None else None, "kiwoom:usa20590"
    previous = _verified_baseline(symbol, exchange, previous_day, True)
    change = (price / previous[0] - 1) * 100 if previous is not None else None
    return price, change, previous_day.isoformat() if previous is not None else None, "kiwoom:after-hours-close"


def validated_change(symbol, exchange, price, *, now=None):
    """Return (percent, close date), or (None, None) until verified.

    One pending read per symbol/session; failures retry after five minutes.
    Prices continue streaming while the read-only baseline is unavailable.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    target, exact = _target(now)
    key = (symbol, exchange, target, exact)
    with _LOCK:
        # FE can arrive while a Yahoo lookup is pending or retrying.
        # Check the dated verified close before the asynchronous task.
        cached = _REGULAR_CLOSE_CACHE.get((symbol, target))
        if cached is not None:
            close, date = cached
            return (price / close - 1) * 100, date
        entry = _CACHE.get(key)
        if entry is None:
            entry = {"future": _POOL.submit(_verified_baseline, symbol, exchange, target, exact), "retry": 0}
            _CACHE[key] = entry
            if len(_CACHE) > 250:
                for old in list(_CACHE)[:100]:
                    if old != key:
                        _CACHE.pop(old, None)
        future = entry["future"]
        if not future.done():
            return None, None
        baseline = future.result()
        if baseline is None:
            if time.monotonic() >= entry["retry"]:
                entry["retry"] = time.monotonic() + 60
                entry["future"] = _POOL.submit(_verified_baseline, symbol, exchange, target, exact)
            return None, None
    close, date = baseline
    return (price / close - 1) * 100, date


def _read_official_close(symbol, exchange, day):
    """Get a dated regular close and independently verified preceding close."""
    from backend.providers.kiwoom_us_quotes import fetch_us_close

    try:
        record = fetch_us_close(symbol, exchange, day)
        if not record or record.get("session_date") != day.isoformat():
            return None
        price = record.get("close")
        if type(price) not in (int, float) or not math.isfinite(price) or price <= 0:
            return None
        previous = _lookup(symbol, exchange, day - dt.timedelta(days=1), False)
        if not previous or previous[1] >= day.isoformat():
            return None
        return (float(price), (price / previous[0] - 1) * 100, previous[1])
    except (OSError, RuntimeError, ValueError, TypeError, KeyError):
        return None


def official_close_quote(symbol, exchange, *, now=None):
    """Return only the confirmed regular close during the 16:00–16:30 ET hold."""
    now = now or dt.datetime.now(dt.timezone.utc)
    local = now.astimezone(_NY)
    if (local.weekday() >= 5 or
            not dt.time(16) <= local.time() < dt.time(16, 30)):
        return None
    day = local.date()
    key = (symbol, exchange, day)
    with _LOCK:
        entry = _OFFICIAL_CACHE.get(key)
        if entry is None:
            entry = {"future": _POOL.submit(_read_official_close, symbol, exchange, day), "retry": 0}
            _OFFICIAL_CACHE[key] = entry
            if len(_OFFICIAL_CACHE) > 250:
                for old in list(_OFFICIAL_CACHE)[:100]:
                    if old != key:
                        _OFFICIAL_CACHE.pop(old, None)
        future = entry["future"]
        if not future.done():
            return None
        result = future.result()
        if result is None:
            if time.monotonic() >= entry["retry"]:
                entry["retry"] = time.monotonic() + 30
                entry["future"] = _POOL.submit(_read_official_close, symbol, exchange, day)
            return None
    price, change, close_date = result
    return {"symbol": symbol, "exchange": exchange, "price": price,
            "change_pct": change, "reference_close_date": close_date,
            "reference_close_session": close_date,
            "received_at_ms": int(now.timestamp() * 1000),
            "stale": False, "source": "kiwoom:regular-close",
            "market_session": "regular_close"}
