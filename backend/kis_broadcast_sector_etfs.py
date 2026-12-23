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

# Only header rates use the regular-session calendar. All underlying quote
# streams and stock percentage semantics remain untouched.
CLOSE_ETFS = {**{symbol: pair[0] for symbol, pair in PROXY_ETFS.items()},
    "XLK":"AMS", "XLV":"AMS", "XLF":"AMS", "XLY":"AMS", "XLC":"AMS",
    "XLI":"AMS", "XLP":"AMS", "XLE":"AMS", "XLU":"AMS", "XLRE":"AMS",
    "XLB":"AMS", "SOXX":"NAS", "XBI":"AMS", "IBIT":"NAS"}
# Official NYSE calendar (2026–28), regular equity/ETF close.
_EARLY_CLOSE_DATES = {dt.date.fromisoformat(day) for day in (
    "2026-11-27", "2026-12-24", "2027-11-26", "2028-07-03", "2028-11-24")}
_HEADER_CLOSE_ROWS = {}
_HEADER_CLOSE_TRIED = {}


def _header_trading_day(day):
    from backend.us_quote_change import _is_trading_day
    # NYSE explicitly observes no New Year's Day holiday in 2028 (Saturday).
    if day == dt.date(2027,12,31):
        return True
    return _is_trading_day(day)


def _previous_header_day(day):
    day -= dt.timedelta(days=1)
    while not _header_trading_day(day):
        day -= dt.timedelta(days=1)
    return day


def _header_close_time(day):
    return dt.time(13) if day in _EARLY_CLOSE_DATES else dt.time(16)


def _header_calendar(now):
    local = now.astimezone(_NY)
    day = local.date()
    trading = _header_trading_day(day)
    end = _header_close_time(day)
    hours = local.time()
    live = trading and dt.time(9,30) <= hours < end
    if live:
        return "live", _previous_header_day(day), dt.datetime.combine(day,end,_NY)
    target = day if trading and hours >= end else _previous_header_day(day)
    next_day = day if trading and hours < dt.time(9,30) else day + dt.timedelta(days=1)
    while not _header_trading_day(next_day):
        next_day += dt.timedelta(days=1)
    return "close", target, dt.datetime.combine(next_day,dt.time(9,30),_NY)


def _regular_header_close_row(symbol, market, payload, day):
    """Return exact regular-day and previous regular-day closes from KIS unadjusted daily history."""
    from backend.us_quote_change import _kis_daily_close_row
    if not isinstance(payload, dict):
        return None
    identity = payload.get("output1")
    if not isinstance(identity,dict) or identity.get("rsym") != "D"+market+symbol:
        return None
    prior = _previous_header_day(day)
    close = _kis_daily_close_row(payload, day)
    previous = _kis_daily_close_row(payload, prior)
    if close is None or previous is None:
        return None
    return {"symbol":symbol, "price":close[0], "change_pct":(close[0]/previous[0]-1)*100,
            "session_date":day.isoformat(), "reference_close_date":prior.isoformat(),
            "source":"kis:regular-session-close"}


def _request_header_closes(symbol, market, day, token, key, secret):
    from backend.kis_night_futures_feed import REST_BASE
    from backend import us_quote_change as close_service
    query=urllib.parse.urlencode({"AUTH":"","EXCD":market,"SYMB":symbol,"GUBN":"0",
                                  "BYMD":day.strftime("%Y%m%d"),"MODP":"0"})
    request=urllib.request.Request(REST_BASE+"/uapi/overseas-price/v1/quotations/dailyprice?"+query,
        headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,
                 "tr_id":"HHDFS76240000","custtype":"P"})
    with close_service._KIS_READ_LOCK:
        delay=close_service._KIS_NEXT_READ-time.monotonic()
        if delay>0:
            time.sleep(delay)
        close_service._KIS_NEXT_READ=time.monotonic()+.6
        with urllib.request.urlopen(request,timeout=5) as response:
            return json.load(response)


def refresh_header_closes(now=None):
    from backend.kis_night_futures_feed import get_access_token
    now=now or dt.datetime.now(dt.timezone.utc)
    _, day, _ = _header_calendar(now)
    local=now.astimezone(_NY)
    # Allow the regular closing auction and daily candle to settle before
    # caching today's closing price. Keep the prior confirmed date, not a
    # live after-hours rate, during this brief settlement interval.
    if day==local.date() and local < dt.datetime.combine(day,_header_close_time(day),_NY)+dt.timedelta(minutes=15):
        day=_previous_header_day(day)
    key,secret=os.getenv("KIS_APP_KEY","").strip(),os.getenv("KIS_APP_SECRET","").strip()
    if not key or not secret:
        return
    with _LOCK:
        due=[(symbol,market) for symbol,market in CLOSE_ETFS.items()
             if (day,symbol) not in _HEADER_CLOSE_ROWS and
             time.monotonic()>=_HEADER_CLOSE_TRIED.get((day,symbol),0)]
    if not due:
        return
    try:
        token=get_access_token(key,secret)
    except (OSError,RuntimeError,ValueError,TypeError):
        return
    for symbol,market in due:
        with _LOCK:
            _HEADER_CLOSE_TRIED[day,symbol]=time.monotonic()+300
        try:
            payload=_request_header_closes(symbol,market,day,token,key,secret)
            row=_regular_header_close_row(symbol,market,payload,day)
            if row:
                with _LOCK:
                    _HEADER_CLOSE_ROWS[day,symbol]=row
        except (OSError,RuntimeError,ValueError,TypeError,KeyError,OverflowError):
            continue
    cutoff=day-dt.timedelta(days=10)
    with _LOCK:
        for cache in (_HEADER_CLOSE_ROWS,_HEADER_CLOSE_TRIED):
            for cache_key in list(cache):
                if cache_key[0]<cutoff:
                    del cache[cache_key]


def header_snapshot(now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    mode, day, boundary=_header_calendar(now)
    prior=_previous_header_day(day)
    with _LOCK:
        # If the just-completed day is not final yet, use the exact last
        # confirmed daily return and expose its date, never a live quote.
        items=[dict(row) for symbol in sorted(CLOSE_ETFS)
               if (row:=_HEADER_CLOSE_ROWS.get((day,symbol)) or
                         _HEADER_CLOSE_ROWS.get((prior,symbol)))]
    return {"mode":mode,"session_date":day.isoformat(),
            "valid_until_ms":int(boundary.timestamp()*1000),"items":items}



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
                refresh_header_closes()
                refresh()
            except Exception as exc:
                print("KIS_BROADCAST_SECTOR_ETF_ERROR=" + type(exc).__name__, flush=True)
            time.sleep(max(5, _INTERVAL - (time.monotonic()-started)))
    threading.Thread(target=loop, name="broadcast-sector-etfs", daemon=True).start()
