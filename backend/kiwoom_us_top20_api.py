"""Serve the existing Kiwoom TOP20 ranking and the in-memory US quote stream."""
import base64
import fcntl
import tempfile
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
import re
import select
import struct
import threading
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from backend.kiwoom_us_live_prices import MARKET_WIDGET_ETF_EXCHANGES, _kiwoom_fe_symbol, _open_us_session

RANKING_FILE = Path("/var/lib/gaemigtp-news/kiwoom-us-top20-news.json")

_US_INDUSTRY_CACHE_LOCK = threading.Lock()
_US_INDUSTRY_MAP_CACHE = {"expires_at": 0.0, "data": None}
_US_INDUSTRY_STOCK_CACHE = {}
_US_INDUSTRY_STOCK_LOCKS = {}
_US_INDUSTRY_ETF_CACHE_LOCK = threading.Lock()
_US_INDUSTRY_ETF_CACHE = {}
_US_INDUSTRY_ETF_TTL = 60
_US_PLATFORM_CACHE_LOCK = threading.Lock()
_US_PLATFORM_CACHE = {"expires_at": 0.0, "data": None}
_US_INDUSTRY_MAP_TTL = 60
_US_INDUSTRY_STOCK_TTL = 1800


def _safe_industry_error(exc):
    value = str(exc)
    return value if re.fullmatch(r"[a-z0-9_]{1,90}", value) else type(exc).__name__


def _get_us_industry_maps():
    from backend.providers.kiwoom_us_industries import fetch_us_industry_maps

    now = time.monotonic()
    with _US_INDUSTRY_CACHE_LOCK:
        cached = _US_INDUSTRY_MAP_CACHE["data"]
        if cached is not None and now < _US_INDUSTRY_MAP_CACHE["expires_at"]:
            return dict(cached)
        try:
            result = fetch_us_industry_maps()
        except Exception:
            if cached is not None:
                return {name: {**data, "stale": True} for name, data in cached.items()}
            raise
        _US_INDUSTRY_MAP_CACHE["data"] = dict(result)
        _US_INDUSTRY_MAP_CACHE["expires_at"] = now + _US_INDUSTRY_MAP_TTL
        return dict(result)


def _get_us_internet_platform_group():
    from backend.providers.kiwoom_us_industries import fetch_us_internet_platform_group
    from backend.providers.kiwoom_us_quotes import KiwoomReadOnlyError

    with _US_PLATFORM_CACHE_LOCK:
        if time.monotonic() >= _US_PLATFORM_CACHE["expires_at"]:
            try:
                _US_PLATFORM_CACHE["data"] = fetch_us_internet_platform_group()
            except KiwoomReadOnlyError:
                _US_PLATFORM_CACHE["data"] = None
            _US_PLATFORM_CACHE["expires_at"] = time.monotonic() + _US_INDUSTRY_MAP_TTL
        return _US_PLATFORM_CACHE["data"]


def _get_us_industry_map(view="legacy"):
    maps = _get_us_industry_maps()
    if view != "heatmap":
        return dict(maps["legacy"])

    heatmap = maps["heatmap"]
    missing = [
        item["key"] for item in heatmap["items"]
        if item["mapping_status"] != "matched"
    ]
    if missing == ["internet_platforms"]:
        platform = _get_us_internet_platform_group()
        if platform is not None:
            from backend.providers.kiwoom_us_industries import rank_us_industry_rows

            items = [
                {**item, **platform} if item["key"] == "internet_platforms" else item
                for item in heatmap["items"]
            ]
            heatmap = {**heatmap, "items": rank_us_industry_rows(items), "mapping_complete": True}
            missing = []
    return {
        **heatmap,
        "view": "heatmap",
        "heatmap_ready": not missing,
        "heatmap_missing": missing,
    }


def _get_us_industry_stocks(industry_key_or_code, sort="marketcap", *, sector_map=None):
    from backend.providers.kiwoom_us_industries import fetch_us_industry_stocks

    if sort not in ("change", "value", "marketcap"):
        raise ValueError("invalid_industry_sort")
    if sector_map is None:
        sector_map = _get_us_industry_map()
    selected = next((
        item for item in sector_map.get("items", [])
        if isinstance(item, dict) and (
            str(item.get("key") or "") == industry_key_or_code
            or str(item.get("code") or "") == industry_key_or_code
            or industry_key_or_code in [str(code) for code in (item.get("codes") or [])]
        )
    ), None)
    if selected is None:
        raise ValueError("invalid_industry_code")
    codes = selected.get("codes") or ([selected.get("code")] if selected.get("code") else [])
    if not codes:
        raise ValueError("invalid_industry_code")

    key = (tuple(str(code) for code in codes), sort)
    now = time.monotonic()
    with _US_INDUSTRY_CACHE_LOCK:
        lock = _US_INDUSTRY_STOCK_LOCKS.setdefault(key, threading.Lock())
    # Coalesce requests for one sector without blocking independent sectors.
    with lock:
        now = time.monotonic()
        with _US_INDUSTRY_CACHE_LOCK:
            cached = _US_INDUSTRY_STOCK_CACHE.get(key)
        if cached and now < cached["expires_at"]:
            return dict(cached["data"])
        try:
            result = fetch_us_industry_stocks(codes, sort, limit=12 if sort == "marketcap" else 36)
        except Exception:
            if cached:
                stale = dict(cached["data"])
                stale["stale"] = True
                return stale
            raise

        items = result.get("items") if isinstance(result, dict) else None
        if not items and cached and cached["data"].get("items"):
            # A successful-but-empty response (Kiwoom briefly has nothing to
            # rank for this sector) must not evict a good previous snapshot or
            # freeze "no stocks" for the full 30-minute TTL -- serve the last
            # good list, marked stale, and retry again soon.
            with _US_INDUSTRY_CACHE_LOCK:
                _US_INDUSTRY_STOCK_CACHE[key] = {"expires_at": time.monotonic() + 60, "data": cached["data"]}
            stale = dict(cached["data"])
            stale["stale"] = True
            return stale

        with _US_INDUSTRY_CACHE_LOCK:
            _US_INDUSTRY_STOCK_CACHE[key] = {
                "expires_at": time.monotonic() + (_US_INDUSTRY_STOCK_TTL if items else 60),
                "data": dict(result),
            }
        return dict(result)


def _display_kiwoom_rate(quote):
    """Never mix Kiwoom's vendor percentage with the verified close-based return."""
    return quote


def _get_us_industry_etf_quotes(background=False):
    """Use verified live ticks, then compute missing ETF rates from Kiwoom REST prices."""
    from backend.providers.kiwoom_us_industries import ETF_TICKERS, fetch_us_etf_quotes
    def current_ticks():
        return {quote["symbol"]: quote for quote in _etf_snapshot()
                if not quote["stale"] and (quote["change_pct"] is not None
                    or quote.get("market_session") == "after_hours_close")}

    live = current_ticks()
    fallback = {}
    if ETF_TICKERS.difference(live):
        # Viewer requests never wait behind a slow Kiwoom refresh: while the
        # background warmer (or another request) holds the lock, serve the
        # last fetched quotes. Only the warmer blocks for a fresh fetch.
        fetching = _US_INDUSTRY_ETF_CACHE_LOCK.acquire(blocking=background)
        try:
            live = current_ticks()
            now = time.monotonic()
            missing = ETF_TICKERS.difference(live)
            due = set(missing) if background else {
                symbol for symbol in missing
                if now >= _US_INDUSTRY_ETF_CACHE.get(symbol, (0.0, None))[0]}
            if not background and any(_US_INDUSTRY_ETF_CACHE.get(symbol, (0.0, None))[1]
                                      for symbol in missing):
                # A cached quote exists: let the warmer refresh it.
                due = set()
            if due and fetching:
                try:
                    fetched = {
                        item["symbol"]: item
                        for item in fetch_us_etf_quotes(symbols=due)
                        if isinstance(item, dict)
                        and item.get("symbol") in due
                        and type(item.get("price")) in (int, float)
                        and math.isfinite(item["price"]) and item["price"] > 0
                        and item.get("exchange") in ("NY", "ND", "NA")
                        and isinstance(item.get("received_at_ms"), int)
                    }
                except Exception:
                    fetched = {}
                refresh_at = time.monotonic() + _US_INDUSTRY_ETF_TTL
                for symbol in due:
                    _, previous = _US_INDUSTRY_ETF_CACHE.get(symbol, (0.0, None))
                    _US_INDUSTRY_ETF_CACHE[symbol] = (refresh_at, fetched.get(symbol, previous))
            now_ms = int(time.time() * 1000)
            # Never display yesterday's REST price as a live ETF move.
            fallback = {symbol: quote for symbol, (_, quote) in list(_US_INDUSTRY_ETF_CACHE.items())
                        if quote and 0 <= now_ms - quote["received_at_ms"] <= 120000}
        finally:
            if fetching:
                _US_INDUSTRY_ETF_CACHE_LOCK.release()
        live = current_ticks()

    # Start every needed last-session read at once; then share one wait budget.
    for symbol in ETF_TICKERS.difference(live):
        _last_session_close(symbol, (fallback.get(symbol) or {}).get("exchange")
                            or _CLOSE_EXCHANGES.get(symbol), wait=0)
    close_deadline = time.monotonic() + 10

    result = []
    for symbol in sorted(ETF_TICKERS):
        quote = live.get(symbol) or fallback.get(symbol) or {}
        if symbol in live:
            percent = quote.get("change_pct")
            close_date = quote.get("reference_close_date")
        else:
            percent, close_date = None, None
            if quote.get("price") and quote.get("exchange"):
                try:
                    # Compare the latest Kiwoom price with the stored after-hours close.
                    percent, close_date = _validated_snapshot_change(
                        symbol, quote["exchange"], quote["price"])
                except (ValueError, TypeError, ArithmeticError):
                    pass
        display = _display_kiwoom_rate({
            "change_pct": percent, "kiwoom_change_pct": quote.get("change_pct") if quote.get("price") else None,
            "stale": _us_close_phase()[0] == "none",
        })
        item = {
            "symbol": symbol,
            "change_pct": display["change_pct"],
            "change_basis": quote.get("change_basis") or display.get("change_basis"),
            "reference_close_date": close_date,
            "received_at_ms": quote.get("received_at_ms", 0),
            "price": quote.get("price"),
            "stale": symbol not in live,
            "source": quote.get("source", "kiwoom:websocket") if symbol in live else "kiwoom:rest",
            "market_session": quote.get("market_session"),
            "close_display_until_ms": quote.get("close_display_until_ms"),
        }
        if quote.get("market_session") == "after_hours_close":
            result.append(item)
            continue
        exchange = quote.get("exchange") or _CLOSE_EXCHANGES.get(symbol)
        held = _us_close_get(symbol, exchange=exchange)
        if not held and item["change_pct"] is None:
            # Allow the background after-hours lookup to finish after trading ends.
            held = _last_session_close(symbol, exchange,
                                       wait=close_deadline - time.monotonic())
        if held:
            item.update({
                "price": held.get("price"),
                "change_pct": held["change_pct"],
                "reference_close_date": held["reference_close_date"],
                "received_at_ms": held["received_at_ms"],
                "stale": False,
                "source": held["source"],
                "market_session": held["market_session"],
                "close_display_until_ms": held.get("close_display_until_ms"),
            })
        result.append(item)
    return result


_LAST_SESSION_CLOSE_LOCK = threading.Lock()
_LAST_SESSION_CLOSE = {}
_LAST_SESSION_CLOSE_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="us-last-close")


def _read_last_session_close(symbol, exchange, session_day):
    try:
        return _read_last_session_close_unsafe(symbol, exchange, session_day)
    except Exception:
        return None


def _read_last_session_close_unsafe(symbol, exchange, session_day):
    from backend.us_quote_change import after_hours_close_summary, next_session_open
    if exchange not in ("ND", "NY", "NA"):
        exchange = _CLOSE_EXCHANGES.get(symbol) or MARKET_WIDGET_ETF_EXCHANGES.get(symbol)
    result = after_hours_close_summary(symbol, session_day, exchange=exchange)
    record_day = session_day
    if not result:
        from backend.us_quote_change import _previous_trading_day
        record_day = _previous_trading_day(session_day)
        result = after_hours_close_summary(symbol, record_day, exchange=exchange)
        if not result:
            return None
    price, change_pct, previous_date, source = result
    if change_pct is not None and not -100 < change_pct < 10000:
        change_pct = None
    return {
        "symbol": symbol, "exchange": exchange, "price": float(price),
        "change_pct": change_pct,
        "reference_close_date": previous_date,
        "reference_close_session": previous_date,
        "session_date": record_day.isoformat(),
        "close_display_until_ms": int(next_session_open(session_day).timestamp() * 1000),
        # Record retrieval time is used only to order payload refreshes.
        "received_at_ms": int(time.time() * 1000),
        "stale": False, "source": source,
        "market_session": "after_hours_close",
    }


def _last_session_close(symbol, exchange=None, now=None, wait=8.0):
    """Return the held after-hours close, or a zero-change baseline for the new session."""
    now = now or datetime.now(timezone.utc)
    phase, phase_day = _us_close_phase(now)
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol):
        return None
    local = now.astimezone(_US_CLOSE_NY)
    if phase == "none":
        session_day = _last_completed_us_session(now)
        mode = "after_hours_close"
    elif phase == "capture":
        from backend.us_quote_change import _target
        session_day = _target(now)[0]
        mode = "session_baseline"
    elif phase == "extended":
        if 16 <= local.hour < 20:
            session_day = local.date()
            mode = "after_hours_close"
        else:
            session_day = _last_completed_us_session(now)
            mode = "session_baseline"
    else:
        return None
    key = (symbol, session_day)
    with _LAST_SESSION_CLOSE_LOCK:
        entry = _LAST_SESSION_CLOSE.get(key)
        cached = entry["future"].result() if entry and entry["future"].done() else None
        if entry is None or (entry["future"].done()
                             and (not cached or cached.get("change_pct") is None
                                  or cached["session_date"] != session_day.isoformat())
                             and time.monotonic() >= entry["retry"]):
            entry = {"future": _LAST_SESSION_CLOSE_POOL.submit(
                         _read_last_session_close, symbol, exchange, session_day),
                     "retry": time.monotonic() + 60, "last_good": cached or
                         (entry.get("last_good") if entry else None)}
            _LAST_SESSION_CLOSE[key] = entry
            for old in [k for k in _LAST_SESSION_CLOSE if k[1] != session_day]:
                _LAST_SESSION_CLOSE.pop(old, None)
        future = entry["future"]
        last_good = entry["last_good"]
    try:
        quote = future.result(timeout=max(0.0, wait)) or last_good
    except Exception:
        quote = last_good
    if not quote:
        return None
    if mode == "session_baseline":
        from backend.us_quote_change import next_session_open
        current_session_day = datetime.strptime(phase_day, "%Y-%m-%d").date()
        quote = dict(
            quote,
            change_pct=0.0,
            reference_close_date=session_day.isoformat(),
            reference_close_session=session_day.isoformat(),
            session_date=current_session_day.isoformat(),
            close_display_until_ms=int(next_session_open(current_session_day).timestamp() * 1000),
            stale=False,
            market_session="session_baseline",
        )
    return quote



def _publish_live_quote(quote):
    global _QQQ_QUOTE
    if not isinstance(quote, dict):
        return
    symbol = quote.get("symbol")
    price = quote.get("price")
    change = quote.get("change_pct")
    if (not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol) or type(price) not in (int, float)
            or not 0 < price < 10000000):
        return
    if change is not None and (type(change) not in (int, float)
                               or not -100 < change < 10000):
        change = None
    from backend.us_quote_change import _session_open, _target
    now = datetime.now(timezone.utc)
    if not _session_open(now):
        return
    session_key = _target(now)[0].isoformat()
    safe = {
        "symbol": symbol, "exchange": quote.get("exchange"), "price": float(price),
        "change_pct": float(change) if change is not None and quote.get("reference_close_date") else None,
        "reference_close_date": quote.get("reference_close_date"),
        "kiwoom_change_pct": quote.get("kiwoom_change_pct"),
        "reference_close_session": session_key,
        "received_at_ms": int(now.timestamp() * 1000), "stale": False,
        "source": "kiwoom:websocket",
    }
    with _QQQ_CHANGED:
        if safe["change_pct"] is None:
            # A pending close lookup must not erase a valid rate from this same session.
            existing = (_TOP20_QUOTES.get(symbol) or _INDUSTRY_QUOTES.get(symbol)
                        or _ETF_QUOTES.get(symbol) or _MARKET_WIDGET_QUOTES.get(symbol)
                        or (_QQQ_QUOTE if symbol == "QQQ" else None))
            if (existing and existing.get("reference_close_session") == session_key
                    and type(existing.get("change_pct")) in (int, float)
                    and type(existing.get("price")) in (int, float)
                    and existing["price"] > 0 and existing["change_pct"] > -100):
                close_price = existing["price"] / (1 + existing["change_pct"] / 100)
                safe["change_pct"] = (safe["price"] / close_price - 1) * 100
                safe["reference_close_date"] = existing.get("reference_close_date")
        if symbol == "QQQ":
            _QQQ_QUOTE = safe
        if symbol in MARKET_WIDGET_ETF_EXCHANGES:
            _MARKET_WIDGET_QUOTES[symbol] = safe
        if symbol in _TOP20_SYMBOLS:
            _TOP20_QUOTES[symbol] = safe
        if symbol in _INDUSTRY_SYMBOLS:
            _INDUSTRY_QUOTES[symbol] = safe
        if symbol in _ETF_SYMBOLS:
            _ETF_QUOTES[symbol] = safe
        if (symbol == "QQQ" or symbol in _TOP20_SYMBOLS
                or symbol in _INDUSTRY_SYMBOLS or symbol in _ETF_SYMBOLS
                or symbol in MARKET_WIDGET_ETF_EXCHANGES):
            _QQQ_CHANGED.notify_all()
    # Preserve the actual Kiwoom trade even while its reference rate is unavailable.
    _remember_after_hours_trade(symbol, float(price), now)
    _us_close_remember(safe, now=now)


def _set_top20_symbols(symbols):
    global _TOP20_SYMBOLS
    with _QQQ_CHANGED:
        if isinstance(symbols, dict):
            _CLOSE_EXCHANGES.update({s: e for s, e in symbols.items() if e in ("ND", "NY", "NA")})
        _TOP20_SYMBOLS = frozenset(symbols)
        for symbol in _TOP20_QUOTES.keys() - _TOP20_SYMBOLS:
            del _TOP20_QUOTES[symbol]
        if "QQQ" in _TOP20_SYMBOLS and _QQQ_QUOTE is not None:
            _TOP20_QUOTES["QQQ"] = _QQQ_QUOTE
        _QQQ_CHANGED.notify_all()


def _set_industry_symbols(symbols):
    global _INDUSTRY_SYMBOLS
    clean = frozenset(
        symbol for symbol in symbols
        if isinstance(symbol, str) and SYMBOL.fullmatch(symbol)
    )
    with _QQQ_CHANGED:
        if isinstance(symbols, dict):
            _CLOSE_EXCHANGES.update({s: e for s, e in symbols.items() if e in ("ND", "NY", "NA")})
        _INDUSTRY_SYMBOLS = clean
        for symbol in _INDUSTRY_QUOTES.keys() - _INDUSTRY_SYMBOLS:
            del _INDUSTRY_QUOTES[symbol]
        _QQQ_CHANGED.notify_all()


def _set_etf_symbols(symbols):
    global _ETF_SYMBOLS
    clean = frozenset(
        symbol for symbol in symbols
        if isinstance(symbol, str) and SYMBOL.fullmatch(symbol)
    )
    with _QQQ_CHANGED:
        if isinstance(symbols, dict):
            _CLOSE_EXCHANGES.update({s: e for s, e in symbols.items() if e in ("ND", "NY", "NA")})
        _ETF_SYMBOLS = clean
        for symbol in _ETF_QUOTES.keys() - _ETF_SYMBOLS:
            del _ETF_QUOTES[symbol]
        _QQQ_CHANGED.notify_all()


def _feed_snapshot(store):
    """Return each session's last verified Kiwoom trade; quiet periods do not expire it."""
    now = datetime.now(timezone.utc)
    closed = _us_close_phase(now)[0] == "none"
    with _QQQ_LOCK:
        quotes = [dict(quote) for quote in store.values()]
    from backend.us_quote_change import _target, validated_change
    session = _target(now)[0].isoformat()
    for quote in quotes:
        same_session = quote.get("reference_close_session") == session
        if not same_session:
            quote["change_pct"] = None
            quote["reference_close_date"] = None
        elif not closed and quote.get("change_pct") is None and quote.get("exchange") in ("ND", "NY", "NA"):
            percent, close_date = validated_change(
                quote["symbol"], quote["exchange"], quote["price"], now=now
            )
            if type(percent) in (int, float) and math.isfinite(percent):
                quote["change_pct"] = percent
                quote["reference_close_date"] = close_date
        if not closed:
            # Persist the latest trade even if its close baseline is still loading.
            _us_close_remember(quote, now=now)
        held = _us_close_get(quote["symbol"], now=now, exchange=quote.get("exchange"))
        if held and (
            held.get("market_session") in ("after_hours_close", "session_baseline")
            or held.get("received_at_ms", 0) > quote.get("received_at_ms", 0)
        ):
            quote.update(held)
            continue
        if held and quote.get("change_pct") is None and held.get("change_pct") is not None:
            quote["change_pct"] = held["change_pct"]
            quote["reference_close_date"] = held.get("reference_close_date")
        # The last trade is still the current price when no newer trade arrives.
        quote["stale"] = closed or not same_session
    if store is _TOP20_QUOTES:
        wanted = _TOP20_SYMBOLS
    elif store is _INDUSTRY_QUOTES:
        wanted = _INDUSTRY_SYMBOLS
    elif store is _ETF_QUOTES:
        wanted = _ETF_SYMBOLS
    else:
        wanted = frozenset(MARKET_WIDGET_ETF_EXCHANGES)
    present = {item["symbol"] for item in quotes}
    for symbol in wanted - present:
        held = _us_close_get(
            symbol, exchange=_CLOSE_EXCHANGES.get(symbol)
            or MARKET_WIDGET_ETF_EXCHANGES.get(symbol), now=now
        )
        if held:
            quotes.append(held)
    return [_display_kiwoom_rate(quote) for quote in quotes]



def _top20_snapshot():
    return _feed_snapshot(_TOP20_QUOTES)


def _industry_snapshot():
    return _feed_snapshot(_INDUSTRY_QUOTES)


def _etf_snapshot():
    return _feed_snapshot(_ETF_QUOTES)


def _get_qqq_rest_snapshot():
    """Fetch one cached QQQ REST snapshot as a fallback for the live FE stream."""
    now = time.monotonic()
    with _QQQ_REST_CACHE_LOCK:
        cached = _QQQ_REST_CACHE["data"]
        if cached is not None and now < _QQQ_REST_CACHE["expires_at"]:
            return dict(cached)
        try:
            from backend.providers.kiwoom_us_quotes import fetch_us_quote

            result = fetch_us_quote("QQQ", "ND")
            price = result.get("current") if isinstance(result, dict) else None
            from backend.us_quote_change import validated_change
            if isinstance(price, bool) or not isinstance(price, (int, float)) or not 0 < price < 10000000:
                raise ValueError("qqq_rest_price_missing")
            change, close_date = _validated_snapshot_change("QQQ", "ND", float(price))
            quote = {
                "symbol": "QQQ",
                "price": float(price),
                "change_pct": float(change) if change is not None else None,
                "reference_close_date": close_date,
                "received_at_ms": int(time.time() * 1000),
                "stale": False,
                "source": "kiwoom:rest",
                "kiwoom_change_pct": result.get("change_pct"),
            }
            _QQQ_REST_CACHE["data"] = quote
            _QQQ_REST_CACHE["expires_at"] = now + _QQQ_REST_TTL
            return dict(quote)
        except Exception:
            _QQQ_REST_CACHE["expires_at"] = now + _QQQ_REST_RETRY_TTL
            return dict(cached) if cached is not None else None


def _market_widget_snapshot():
    return _feed_snapshot(_MARKET_WIDGET_QUOTES)


def _get_market_widget_quotes():
    """Return current ticks or cached Kiwoom REST prices for SPY and DIA."""
    from backend.providers.kiwoom_us_quotes import fetch_us_quote

    if _us_close_phase()[0] == "none":
        return [quote for quote in _market_widget_snapshot()
                if quote.get("market_session") == "after_hours_close"]

    from backend.us_quote_change import _target
    reference_session = _target(datetime.now(timezone.utc))[0].isoformat()
    now_ms = int(time.time() * 1000)
    live = {quote["symbol"]: quote for quote in _market_widget_snapshot()
            if not quote["stale"] and quote.get("source") == "kiwoom:websocket"
            and 0 <= now_ms - quote["received_at_ms"] <= _QQQ_STALE_MS}
    for symbol in MARKET_WIDGET_ETF_EXCHANGES.keys() - live.keys():
        with _MARKET_WIDGET_REST_LOCK:
            refresh_at, quote = _MARKET_WIDGET_REST_CACHE.get(symbol, (0.0, None))
            if quote and quote.get("reference_close_date") != reference_session:
                quote = dict(quote, change_pct=None, reference_close_date=None)
            if time.monotonic() >= refresh_at:
                try:
                    result = fetch_us_quote(symbol, MARKET_WIDGET_ETF_EXCHANGES[symbol])
                    price = result["current"]
                    if type(price) not in (int, float) or not 0 < price < 10000000:
                        raise ValueError("market_widget_rest_quote_missing")
                    from backend.us_quote_change import validated_change
                    change, close_date = _validated_snapshot_change(symbol, MARKET_WIDGET_ETF_EXCHANGES[symbol], float(price))
                    if change is not None and not -100 < change < 10000:
                        raise ValueError("market_widget_rest_quote_missing")
                except Exception:
                    refresh_at = time.monotonic() + _QQQ_REST_RETRY_TTL
                else:
                    refresh_at = time.monotonic() + _QQQ_REST_TTL
                    quote = {
                        "symbol": symbol, "price": float(price), "change_pct": change,
                        "exchange": MARKET_WIDGET_ETF_EXCHANGES[symbol],
                        "reference_close_date": close_date,
                        "received_at_ms": int(time.time() * 1000), "stale": False,
                        "source": "kiwoom:rest",
                        "kiwoom_change_pct": result.get("change_pct"),
                    }
                _MARKET_WIDGET_REST_CACHE[symbol] = (refresh_at, quote)
            age = int(time.time() * 1000) - quote["received_at_ms"] if quote else None
            if quote and 0 <= age <= 120000 and quote.get("change_pct") is None:
                change, close_date = _validated_snapshot_change(
                    symbol, MARKET_WIDGET_ETF_EXCHANGES[symbol], quote["price"],
                    snapshot_at=datetime.fromtimestamp(quote["received_at_ms"] / 1000, timezone.utc))
                if change is not None:
                    quote.update(change_pct=change, reference_close_date=close_date)
            if quote and quote.get("change_pct") is not None:
                _us_close_remember(quote)
            held = _us_close_get(symbol, exchange=MARKET_WIDGET_ETF_EXCHANGES[symbol])
            # A saved close must not suppress a newer verified REST quote.
            if (quote and 0 <= age <= _QQQ_REST_STALE_MS
                    and (not held or quote["received_at_ms"] >= held["received_at_ms"])):
                live[symbol] = dict(quote)
            elif held:
                live[symbol] = held
            elif quote and 0 <= age < _MARKET_WIDGET_REST_MAX_AGE_MS:
                live[symbol] = dict(quote)
    return [_display_kiwoom_rate(live[symbol]) for symbol in sorted(live)]


def _qqq_snapshot():
    held = _us_close_get("QQQ", exchange="ND")
    if held or _us_close_phase()[0] == "none":
        return held
    now_ms = int(time.time() * 1000)
    with _QQQ_LOCK:
        live = dict(_QQQ_QUOTE) if _QQQ_QUOTE else None
    if live is not None and now_ms - live["received_at_ms"] <= _QQQ_STALE_MS:
        live["stale"] = False
        return _display_kiwoom_rate(live)

    fallback = _get_qqq_rest_snapshot()
    candidates = [quote for quote in (live, fallback) if quote is not None]
    if not candidates:
        return None
    quote = max(candidates, key=lambda item: item["received_at_ms"])
    max_age = _QQQ_REST_STALE_MS if quote.get("source") == "kiwoom:rest" else _QQQ_STALE_MS
    quote["stale"] = now_ms - quote["received_at_ms"] > max_age
    return _display_kiwoom_rate(quote)


def _recv_exact(sock, length):
    chunks = []
    remaining = length
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _read_websocket_control_frame(sock):
    header = _recv_exact(sock, 2)
    if not header:
        return None, None
    opcode = header[0] & 0x0F
    masked = bool(header[1] & 0x80)
    length = header[1] & 0x7F
    if length == 126:
        extended = _recv_exact(sock, 2)
        if not extended:
            return None, None
        length = struct.unpack("!H", extended)[0]
    elif length == 127:
        extended = _recv_exact(sock, 8)
        if not extended:
            return None, None
        length = struct.unpack("!Q", extended)[0]
    if length > 125:
        return opcode, b""
    mask = _recv_exact(sock, 4) if masked else None
    if masked and not mask:
        return None, None
    payload = _recv_exact(sock, length) if length else b""
    if payload is None:
        return None, None
    if mask:
        payload = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
    return opcode, payload


def _websocket_text_frame(payload, opcode=0x1):
    length = len(payload)
    first = 0x80 | opcode
    if length < 126:
        header = bytes((first, length))
    elif length <= 65535:
        header = bytes((first, 126)) + struct.pack("!H", length)
    else:
        header = bytes((first, 127)) + struct.pack("!Q", length)
    return header + payload


_US_INDUSTRY_WARM_SECONDS = 40


def _start_industry_warmer():
    """Keep the heatmap and its ETF rates fresh so no viewer waits on Kiwoom."""
    def runner():
        while True:
            try:
                _refresh_targeted_live_quotes()
                _get_us_industry_etf_quotes(background=True)
                _get_us_industry_map_with_stocks("heatmap")
            except Exception:
                pass
            time.sleep(_US_INDUSTRY_WARM_SECONDS)

    threading.Thread(target=runner, name="us-industry-warmer", daemon=True).start()


def _start_kis_night_futures_feed():
    import asyncio
    from backend.kis_night_futures_feed import run_kis_night_futures_feed

    def runner():
        asyncio.run(run_kis_night_futures_feed(_publish_night_futures))

    thread = threading.Thread(target=runner, name="kis-night-futures", daemon=True)
    thread.start()
    print("KIS_NIGHT_FUTURES_THREAD_STARTED", flush=True)


def _start_qqq_feed():
    import asyncio
    from backend.kiwoom_us_live_prices import run_qqq_fe_stream

    def runner():
        asyncio.run(run_qqq_fe_stream(
            _publish_live_quote,
            on_top20=_set_top20_symbols,
            on_industry=_set_industry_symbols,
            on_etf=_set_etf_symbols,
            get_industry_symbols=get_us_industry_stock_symbols,
            get_etf_symbols=get_us_etf_symbols,
        ))

    thread = threading.Thread(target=runner, name="kiwoom-qqq-fe", daemon=True)
    thread.start()
    print("KIWOOM_QQQ_FE_THREAD_STARTED", flush=True)



def read_top20(path=RANKING_FILE):
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("top20_local_file_unavailable")
    if path.stat().st_size > 128000:
        raise ValueError("top20_file_too_large")
    data = json.loads(path.read_text(encoding="utf-8"))
    captured_at = None
    if isinstance(data, dict):
        try:
            captured_at = datetime.fromisoformat(str(data.get("captured_at") or "").replace("Z", "+00:00"))
            if captured_at.tzinfo is None:
                captured_at = captured_at.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pass
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in (
        ("schema_version", 1), ("source", "kiwoom"), ("market", "US"),
        ("rank_type", "trading_value"))):
        raise ValueError("top20_invalid_metadata")
    rows = data.get("items")
    if not isinstance(rows, list) or len(rows) != 20:
        raise ValueError("top20_incomplete")
    seen = set()
    items = []
    from backend.us_quote_change import _session_open, _target
    now = datetime.now(timezone.utc)
    session_key = _target(now)[0].isoformat()
    session_open = _session_open(now)
    with _QQQ_LOCK:
        confirmed = {symbol: quote for symbol, quote in _TOP20_QUOTES.items()
                     if session_open
                     and quote.get("reference_close_session") == session_key
                     and 0 <= int(now.timestamp() * 1000) - quote["received_at_ms"] <= _QQQ_STALE_MS}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError("top20_invalid_row")
        symbol = row.get("symbol")
        if row.get("rank") != index or not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol) or symbol in seen:
            raise ValueError("top20_invalid_ranking")
        seen.add(symbol)
        name = row.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("top20_invalid_name")
        held = _us_close_get(symbol, exchange=row.get("exchange"))
        if held:
            current_price = held["price"]
            current_pct = held["change_pct"]
            close_date = held["reference_close_date"]
        elif symbol in confirmed:
            current_price = confirmed[symbol]["price"]
            current_pct = _display_kiwoom_rate(confirmed[symbol])["change_pct"]
            close_date = confirmed[symbol].get("reference_close_date")
        else:
            current_price = row.get("price")
            current_pct, close_date = None, None
            exchange = row.get("exchange")
            if type(current_price) in (int, float) and 0 < current_price < 10000000 and exchange in ("ND", "NY", "NA"):
                current_pct, close_date = _validated_snapshot_change(
                    symbol, exchange, current_price,
                    snapshot_at=captured_at if captured_at is not None else False,
                )
        item = {
            "rank": index,
            "symbol": symbol,
            "name": name,
            "exchange": row.get("exchange"),
            "company_key": row.get("company_key"),
            "price": current_price,
            "change_pct": current_pct,
            "reference_close_date": close_date,
            "market_session": held.get("market_session") if held else None,
            "trading_value": row.get("trading_value"),
            "volume": row.get("volume"),
        }
        value = item["trading_value"]
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            item["trading_value_text"] = "$" + format(value, ",.0f")
        else:
            item["trading_value_text"] = None
        items.append(item)
    return {
        "ok": True, "market": "us", "source": "kiwoom",
        "currency": "USD", "captured_at": data.get("captured_at"),
        "items": items,
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/ws/us-live-quotes":
            return self._serve_qqq_websocket()
        if path.path == "/health":
            return self._json(200, {"ok": True, "service": "kiwoom-us-top20-api"})
        if path.path == "/market/us-industry-etf-quotes":
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "items": []})
            return self._json(200, {"ok": True, "items": _get_us_industry_etf_quotes()})
        if path.path == "/market/us-etf-quotes" and "indicator" in parse_qs(path.query):
            try:
                from backend.kis_market_indicators import snapshot
            except ModuleNotFoundError as exc:
                if exc.name != "backend.kis_market_indicators":
                    raise
                return self._json(503, {"ok": False, "error": "kis_indicator_module_unavailable"})
            indicator = parse_qs(path.query).get("indicator", [""])[0]
            result = snapshot(indicator)
            return self._json(200 if result.get("ok") else 503, result)
        if path.path == "/market/us-etf-quotes":
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "items": []})
            return self._json(200, {"ok": True, "items": _get_market_widget_quotes()})
        if path.path == "/market/us-industries":
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "error": "industry_api_unavailable", "items": []})
            try:
                params = parse_qs(path.query)
                view = "heatmap" if params.get("view") == ["heatmap"] else "legacy"
                result = (_get_us_industry_map_with_stocks(view)
                          if params.get("include_stocks") == ["1"] else _get_us_industry_map(view))
            except Exception as exc:
                return self._json(503, {"ok": False, "error": _safe_industry_error(exc), "items": []})
            return self._json(200, result)
        if path.path != "/market/trading-value" or parse_qs(path.query).get("market") != ["us"]:
            return self._json(404, {"ok": False, "error": "not_found", "items": []})
        try:
            result = read_top20()
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            # Expose only the error class, never private filesystem details.
            return self._json(503, {"ok": False, "items": [], "error": type(exc).__name__})
        self._json(200, result)


    def _serve_qqq_websocket(self):
        if not getattr(self.server, "qqq_feed_enabled", False):
            return self._json(503, {"ok": False, "error": "qqq_feed_unavailable"})
        origin = self.headers.get("Origin", "")
        if not _origin_allowed(origin):
            return self._json(403, {"ok": False, "error": "origin_not_allowed"})
        key = self.headers.get("Sec-WebSocket-Key", "")
        if (self.headers.get("Upgrade", "").lower() != "websocket"
                or "upgrade" not in self.headers.get("Connection", "").lower()
                or self.headers.get("Sec-WebSocket-Version") != "13"
                or not key):
            return self._json(400, {"ok": False, "error": "websocket_upgrade_required"})
        try:
            decoded_key = base64.b64decode(key, validate=True)
        except (ValueError, TypeError):
            return self._json(400, {"ok": False, "error": "invalid_websocket_key"})
        if len(decoded_key) != 16:
            return self._json(400, {"ok": False, "error": "invalid_websocket_key"})
        if not _QQQ_WS_CLIENTS.acquire(blocking=False):
            return self._json(503, {"ok": False, "error": "websocket_capacity_reached"})

        try:
            accept = base64.b64encode(
                hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()
            ).decode("ascii")
            self.close_connection = True
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept)
            self.end_headers()
            self.wfile.flush()
            last_signature = object()
            last_heartbeat = 0.0
            last_top20_at = 0.0
            last_top20_message = None
            last_industry_message = None
            last_market_widget_message = None
            last_night_futures_message = None
            while True:
                quote = _qqq_snapshot()
                signature = ((quote["received_at_ms"], quote["stale"], quote.get("market_session"))
                             if quote is not None else None)
                now = time.monotonic()
                if signature != last_signature or now - last_heartbeat >= 10:
                    payload = json.dumps(
                        {"type": "quote", "quote": quote},
                        separators=(",", ":"), allow_nan=False,
                    ).encode("utf-8")
                    self.connection.sendall(_websocket_text_frame(payload))
                    last_signature = signature
                    last_heartbeat = now
                if now - last_top20_at >= 0.5:
                    latest = json.dumps(
                        {"type": "quotes", "items": _top20_snapshot()},
                        separators=(",", ":"), allow_nan=False,
                    ).encode("utf-8")
                    if latest != last_top20_message:
                        self.connection.sendall(_websocket_text_frame(latest))
                        last_top20_message = latest
                    latest_industry = json.dumps(
                        {"type": "industry-quotes", "items": _industry_snapshot() + _etf_snapshot()},
                        separators=(",", ":"), allow_nan=False,
                    ).encode("utf-8")
                    if latest_industry != last_industry_message:
                        self.connection.sendall(_websocket_text_frame(latest_industry))
                        last_industry_message = latest_industry
                    latest_market_widgets = json.dumps(
                        {"type": "market-etf-quotes", "items": _market_widget_snapshot()},
                        separators=(",", ":"), allow_nan=False,
                    ).encode("utf-8")
                    if latest_market_widgets != last_market_widget_message:
                        self.connection.sendall(_websocket_text_frame(latest_market_widgets))
                        last_market_widget_message = latest_market_widgets
                    latest_night_futures = json.dumps(
                        {"type": "night-futures-quote", "quote": _night_futures_snapshot()},
                        separators=(",", ":"), allow_nan=False,
                    ).encode("utf-8")
                    if latest_night_futures != last_night_futures_message:
                        self.connection.sendall(_websocket_text_frame(latest_night_futures))
                        last_night_futures_message = latest_night_futures
                    last_top20_at = now
                with _QQQ_CHANGED:
                    _QQQ_CHANGED.wait(timeout=1.0)
                readable = self.connection.pending() > 0
                if not readable:
                    readable, _, _ = select.select([self.connection], [], [], 0)
                    readable = bool(readable)
                if readable:
                    opcode, payload = _read_websocket_control_frame(self.connection)
                    if opcode is None or opcode == 0x8:
                        if opcode == 0x8:
                            self.connection.sendall(_websocket_text_frame(payload or b"", opcode=0x8))
                        break
                    if opcode == 0x9:
                        self.connection.sendall(_websocket_text_frame(payload or b"", opcode=0xA))
        except (OSError, ValueError):
            pass
        finally:
            _QQQ_WS_CLIENTS.release()

    def _json(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=15" if status == 200 else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        origin = self.headers.get("Origin", "")
        if _origin_allowed(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        pass



class BoundedTLSServer(ThreadingHTTPServer):
    """Bound TLS handshakes so a stalled client cannot block the TOP20 origin."""
    request_queue_size = 128
    daemon_threads = True

    def get_request(self):
        sock, address = self.socket.accept()
        sock.settimeout(4)
        try:
            wrapped = self.ssl_context.wrap_socket(sock, server_side=True)
            wrapped.settimeout(10)
            return wrapped, address
        except OSError:
            sock.close()
            raise


def main():
    import sys
    if sys.argv[1:] not in ([], ["--tls"]):
        raise SystemExit("unsupported_api_mode")
    tls = sys.argv[1:] == ["--tls"]
    # Plain HTTP remains loopback-only; the separately managed TLS listener is public.
    host, port = ("0.0.0.0", 443) if tls else (ADDRESS, PORT)
    server_class = BoundedTLSServer if tls else ThreadingHTTPServer
    with server_class((host, port), Handler) as server:
        if tls:
            import ssl
            cert_dir = Path("/var/lib/gaemigtp-news")
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(
                certfile=str(cert_dir / "quotes-origin.crt"),
                keyfile=str(cert_dir / "quotes-origin.key"),
            )
            server.ssl_context = ctx
        server.qqq_feed_enabled = tls
        if tls:
            _start_qqq_feed()
            _start_industry_warmer()
            _start_kis_night_futures_feed()
        server.serve_forever()


if __name__ == "__main__":
    # The systemd entry point uses -m. Baseline helpers must read the running
    # process's Kiwoom capture cache, including the final unsaved trade.
    import sys
    sys.modules["backend.kiwoom_us_top20_api"] = sys.modules[__name__]
    main()
