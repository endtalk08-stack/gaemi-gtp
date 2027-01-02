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
_US_HEATMAP_METADATA_CACHE = {"expires_at": 0.0, "data": None}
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



_US_OFFICIAL_RANK_LOCK = threading.Lock()
_US_OFFICIAL_RANK_CACHE = {"expires_at": 0.0, "data": None, "mode": None}
_US_OFFICIAL_RANK_PATH = Path("/var/lib/gaemigtp-news/us-official-sector-ranks-last-good.json")


def _valid_us_official_rank_snapshot(data, now):
    try:
        if not (data.get("ok") is True and data.get("market") == "us"
                and data.get("source") == "kiwoom:usa10101+usa23000+usa23100"
                and data.get("sector_count") == data.get("valid_count") == 41):
            return False
        stamp = datetime.fromisoformat(data["fetched_at"])
        if not timedelta(0) <= now-stamp <= timedelta(days=10):
            return False
        rows = data["items"] + data["weak_items"]
        if len(data["items"]) != 3 or len(data["weak_items"]) != 3:
            return False
        if [row["rank"] for row in rows] != [1, 2, 3, 41, 40, 39]:
            return False
        if len({row["code"] for row in rows}) != 6:
            return False
        for row in rows:
            if not isinstance(row["name"], str) or not math.isfinite(row["change_pct"]):
                return False
            stocks = row["stocks"]
            if len(stocks) != 3 or len({stock["symbol"] for stock in stocks}) != 3:
                return False
            if not all(isinstance(stock["name"], str) and stock["name"] and
                       math.isfinite(stock["change_pct"]) for stock in stocks):
                return False
        return True
    except (KeyError, AttributeError, TypeError, ValueError):
        return False


def _save_us_official_rank_snapshot(data):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=_US_OFFICIAL_RANK_PATH.parent,
                                         prefix=".us-official-ranks-", delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, _US_OFFICIAL_RANK_PATH)
    except OSError:
        pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def _get_us_official_ranks():
    """On-demand board-only cache; reuse the already requested raw 41 industry returns."""
    from backend.providers.kiwoom_us_industries import fetch_us_official_rank_members
    now = datetime.now(timezone.utc)
    # Only six member requests per shared 120-second regular-session cache;
    # outside regular trading, keep last successful data and refresh less often.
    mode = "live" if _us_close_phase(now)[0] == "capture" else "closed"
    with _US_OFFICIAL_RANK_LOCK:
        saved = _US_OFFICIAL_RANK_CACHE["data"]
        if saved is None:
            try:
                if _US_OFFICIAL_RANK_PATH.stat().st_size <= 128000:
                    candidate = json.loads(_US_OFFICIAL_RANK_PATH.read_text(encoding="utf-8"))
                    if _valid_us_official_rank_snapshot(candidate, now):
                        saved = candidate
                        _US_OFFICIAL_RANK_CACHE["data"] = saved
            except (OSError, ValueError):
                pass
        if saved is not None and not _valid_us_official_rank_snapshot(saved, now):
            saved = None
            _US_OFFICIAL_RANK_CACHE["data"] = None
        if mode == _US_OFFICIAL_RANK_CACHE["mode"] and time.monotonic() < _US_OFFICIAL_RANK_CACHE["expires_at"]:
            return {**saved, "mode": mode} if saved else {"ok": False, "error": "us_official_ranks_unavailable"}
        ttl = 120 if mode == "live" else 1800
        source = None
        try:
            source = _get_us_industry_maps().get("official")
            if not source or not source.get("ok") or source.get("stale"):
                raise ValueError("us_official_industry_incomplete")
            rows = source["items"]
            # Use the true original 1,2,3 and 41,40,39 ranks. No duplicate sectors.
            strong = [{**row, "stocks": fetch_us_official_rank_members(row["code"], descending=True)}
                      for row in rows[:3]]
            weak = [{**row, "stocks": fetch_us_official_rank_members(row["code"], descending=False)}
                    for row in rows[-1:-4:-1]]
            result = {"ok": True, "market": "us", "source": "kiwoom:usa10101+usa23000+usa23100",
                      "fetched_at": source["fetched_at"], "mode": mode, "stale": False,
                      "sector_count": 41, "valid_count": 41, "items": strong, "weak_items": weak}
            if not _valid_us_official_rank_snapshot(result, datetime.now(timezone.utc)):
                raise ValueError("us_official_members_incomplete")
        except Exception as exc:
            _US_OFFICIAL_RANK_CACHE.update(expires_at=time.monotonic() + (120 if mode == "live" else 600), mode=mode)
            if saved:
                _US_OFFICIAL_RANK_CACHE["data"] = {**saved, "stale": True}
                return {**saved, "mode": mode, "stale": True}
            return {"ok": False, "error": _safe_industry_error(exc), "market": "us",
                    "sector_count": source.get("sector_count") if source else None,
                    "valid_count": source.get("valid_count") if source else None}
        _US_OFFICIAL_RANK_CACHE.update(data=result, expires_at=time.monotonic()+ttl, mode=mode)
        _save_us_official_rank_snapshot(result)
        return result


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



def _get_us_heatmap_metadata():
    from backend.providers.kiwoom_us_industries import fetch_us_heatmap_metadata

    with _US_INDUSTRY_CACHE_LOCK:
        now = time.monotonic()
        cached = _US_HEATMAP_METADATA_CACHE["data"]
        if cached is not None and now < _US_HEATMAP_METADATA_CACHE["expires_at"]:
            return dict(cached)
        try:
            result = fetch_us_heatmap_metadata()
        except Exception:
            if cached is not None:
                _US_HEATMAP_METADATA_CACHE["expires_at"] = now + 60
                return {**cached, "stale": True}
            raise
        # Industry identities change rarely; quote streams and ETF rankings
        # continue independently. Never refresh the 41-sector returns here.
        _US_HEATMAP_METADATA_CACHE.update(data=result, expires_at=now + 86400)
        return dict(result)


def _get_us_industry_map(view="legacy"):
    if view != "heatmap":
        return dict(_get_us_industry_maps()["legacy"])

    heatmap = _get_us_heatmap_metadata()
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
                if not quote.get("stale")
                and type(quote.get("price")) in (int, float)
                and math.isfinite(quote["price"]) and quote["price"] > 0}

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
    from backend.us_quote_change import after_hours_close_summary, next_session_open, _verified_baseline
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
    regular = _verified_baseline(symbol, exchange, record_day, True)
    if change_pct is not None and not -100 < change_pct < 10000:
        change_pct = None
    return {
        "symbol": symbol, "exchange": exchange, "price": float(price),
        "change_pct": change_pct,
        "reference_close_date": previous_date,
        "reference_close_session": previous_date,
        "session_date": record_day.isoformat(),
        "regular_close_price": regular[0] if regular else None,
        "close_display_until_ms": int(next_session_open(session_day).timestamp() * 1000),
        # Record retrieval time is used only to order payload refreshes.
        "received_at_ms": int(time.time() * 1000),
        "stale": False, "source": source,
        "market_session": "after_hours_close",
    }


def _last_session_close(symbol, exchange=None, now=None, wait=8.0):
    """Return the held last price, rebased to the regular close for the new session."""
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
                                  or cached.get("regular_close_price") is None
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
        baseline = quote.get("regular_close_price")
        verified = quote.get("session_date") == session_day.isoformat() and type(baseline) in (int, float) and baseline > 0
        quote = dict(
            quote,
            change_pct=(quote["price"] / baseline - 1) * 100 if verified else None,
            reference_close_date=session_day.isoformat() if verified else None,
            reference_close_session=session_day.isoformat(),
            session_date=current_session_day.isoformat(),
            close_display_until_ms=int(next_session_open(current_session_day).timestamp() * 1000),
            stale=False,
            market_session="session_baseline",
        )
    return quote

# Fixed, user-selected heatmap slots, never an automatic TOP100 subscription.
_FEATURED_INDUSTRY_STOCKS = {
    "semiconductors": {"NVDA": "ND", "MU": "ND", "SNDK": "ND", "AMD": "ND",
                       "AVGO": "ND", "INTC": "ND", "TSM": "NY", "MRVL": "ND",
                       "ASML": "ND", "LRCX": "ND", "AMAT": "ND", "SKHY": "ND"},
    "software": {"ANT": "ND", "AAPL": "ND", "MSFT": "ND", "PANW": "ND",
                 "CRWD": "ND", "ORCL": "NY", "CSCO": "ND", "PLTR": "ND"},
    "healthcare": {"LLY": "NY", "GILD": "ND", "MRNA": "ND", "UNH": "NY"},
    "bitcoin_related": {"MSTR": "ND", "COIN": "ND", "IREN": "ND"},
    "energy": {"GEV": "NY", "LNG": "NY", "XOM": "NY", "CVX": "NY"},
    "communication": {"SPCX": "ND", "META": "ND", "GOOGL": "ND", "APP": "ND"},
    "finance": {"JPM": "NY", "V": "NY", "BRKB": "NY", "MA": "NY"},
    "consumer_staples": {"WMT": "ND", "COST": "ND", "KO": "NY", "PEP": "ND"},
    "industrials": {"BE": "NY", "UBER": "NY", "VRT": "NY"},
    "consumer_discretionary": {"TSLA": "ND", "AMZN": "ND", "HD": "NY", "BKNG": "ND"},
}
_FEATURED_IDENTITY_LOCK = threading.Lock()
_FEATURED_IDENTITIES = {}
_FEATURED_RETRY_AT = {}

# Keep the explicitly targeted symbols on the existing Kiwoom stream and
# use the same read-only quote TR as a fallback when their FE ticks are absent.
# LNG is already a visible energy slot; this only guarantees its feed/fallback.
_TARGETED_LIVE_STOCKS = {"HD": "NY", "CIEN": "NY", "BRKB": "NY", "LNG": "NY"}
_TARGETED_LIVE_QUOTES_LOCK = threading.Lock()
_TARGETED_LIVE_QUOTES = {}
_TARGETED_LIVE_QUOTE_TTL_MS = 90_000


def _targeted_live_quote(symbol, now_ms=None):
    if symbol not in _TARGETED_LIVE_STOCKS:
        return None
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    with _TARGETED_LIVE_QUOTES_LOCK:
        quote = _TARGETED_LIVE_QUOTES.get(symbol)
        quote = dict(quote) if isinstance(quote, dict) else None
    if not quote:
        return None
    age = now_ms - int(quote.get("received_at_ms") or 0)
    return quote if 0 <= age <= _TARGETED_LIVE_QUOTE_TTL_MS else None


def _publish_targeted_live_quote(symbol, quote):
    """Publish a cached or freshly fetched fallback once its FE membership is ready."""
    if not isinstance(quote, dict):
        return False
    with _QQQ_CHANGED:
        published = False
        if symbol in _TOP20_SYMBOLS:
            _TOP20_QUOTES[symbol] = dict(quote)
            published = True
        if symbol in _INDUSTRY_SYMBOLS:
            _INDUSTRY_QUOTES[symbol] = dict(quote)
            published = True
        if published:
            _QQQ_CHANGED.notify_all()
    return published


def _refresh_targeted_live_quotes(*, force=False):
    """Refresh only HD, CIEN, BRKB and LNG through Kiwoom's existing read-only TR."""
    if not force and not _open_us_session():
        return 0
    from backend.providers.kiwoom_us_industries import _call_once, _number, _positive_price

    refreshed = 0
    for symbol, exchange in _TARGETED_LIVE_STOCKS.items():
        now_ms = int(time.time() * 1000)
        if not force:
            with _QQQ_LOCK:
                live = _TOP20_QUOTES.get(symbol) or _INDUSTRY_QUOTES.get(symbol)
            if (live and 0 <= now_ms - int(live.get("received_at_ms") or 0) <= _QQQ_STALE_MS):
                continue
            cached = _targeted_live_quote(symbol, now_ms)
            if cached:
                # The first warmer pass can run before the WebSocket feed has
                # completed FE registration. Re-publish the cached REST value
                # after membership becomes available instead of waiting for TTL.
                _publish_targeted_live_quote(symbol, cached)
                continue
        try:
            record = _call_once("usa20100", {
                "stex_tp": exchange,
                "stk_cd": _kiwoom_fe_symbol(symbol, exchange),
            })
            if not isinstance(record, dict):
                continue
            if str(record.get("stk_cd") or "").strip().upper() != symbol:
                continue
            returned_exchange = str(record.get("stex_tp") or "").strip().upper()
            returned_exchange = {"1": "NY", "2": "ND", "3": "NA"}.get(
                returned_exchange, returned_exchange
            )
            if returned_exchange and returned_exchange != exchange:
                continue
            price = _positive_price(record.get("cur_prc"))
            change = _number(record.get("flu_rt"))
            if price is None or not 0 < price < 10_000_000:
                continue
            if change is None or not -100 < change < 10_000:
                # Only LNG may display a valid live price while its percentage
                # is unavailable. All other targeted symbols keep the old gate.
                if symbol != "LNG":
                    continue
                change = None
            now = datetime.now(timezone.utc)
            now_ms = int(now.timestamp() * 1000)
            from backend.us_quote_change import _target
            session_key = _target(now)[0].isoformat()
            validated_pct, close_date = _validated_snapshot_change(
                symbol, exchange, price, now=now
            )
            has_validated_pct = (
                type(validated_pct) in (int, float)
                and math.isfinite(validated_pct) and validated_pct > -100
            )
            selected_pct = validated_pct if has_validated_pct else change
            quote = {
                "symbol": symbol, "exchange": exchange, "price": price,
                "change_pct": float(selected_pct) if selected_pct is not None else None,
                "change_basis": ("validated" if has_validated_pct else
                                 "kiwoom" if change is not None else None),
                "reference_close_date": close_date if has_validated_pct else None,
                "reference_close_session": session_key,
                "kiwoom_change_pct": change,
                "received_at_ms": now_ms,
                "stale": False, "source": "kiwoom:rest",
            }
            with _TARGETED_LIVE_QUOTES_LOCK:
                _TARGETED_LIVE_QUOTES[symbol] = dict(quote)
            # Publish to the existing WebSocket stores when membership is ready.
            _publish_targeted_live_quote(symbol, quote)
            refreshed += 1
        except Exception:
            # Keep the last good value only until its short freshness TTL expires.
            continue
    return refreshed


def _featured_identity(row, symbol, exchange):
    if not isinstance(row, dict):
        return None
    name = row.get("name")
    row_symbol = str(row.get("symbol") or "").strip().upper()
    row_exchange = str(row.get("exchange") or "").strip().upper()
    if (row_symbol != symbol or row_exchange != exchange
            or not isinstance(name, str) or not name.strip() or len(name) > 100):
        return None
    return {"symbol": symbol, "exchange": exchange, "name": name.strip()}


def _featured_rank_identities():
    """Reuse existing local Kiwoom identity metadata, not ranking prices."""
    found = {}
    for path, count in ((RANKING_FILE, 20),
                        (RANKING_FILE.with_name("kiwoom-us-top100-news.json"), 100)):
        try:
            if path.is_symlink():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = data.get("items")
            if (data.get("schema_version") != 1 or data.get("source") != "kiwoom"
                    or data.get("market") != "US" or data.get("rank_type") != "trading_value"
                    or not isinstance(rows, list) or len(rows) != count
                    or not all(isinstance(r, dict) for r in rows)
                    or [r.get("rank") for r in rows] != list(range(1, count+1))
                    or len({r.get("symbol") for r in rows}) != count):
                continue
            for row in rows:
                symbol = row.get("symbol")
                if isinstance(symbol, str):
                    found.setdefault(symbol, row)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return found


def _get_featured_stock_rows(items, *, resolve_missing=False, wanted_groups=None):
    """Separate featured slots from legacy candidate lists."""
    from backend.providers.kiwoom_us_industries import _call_once, _issuer_key
    by_symbol = {}
    for sector in items:
        for stock in sector.get("stocks", []):
            if isinstance(stock, dict):
                by_symbol.setdefault(stock.get("symbol"), stock)
    with _US_INDUSTRY_CACHE_LOCK:
        for sector in items:
            if sector.get("key") not in ("semiconductors", "software", "it_hardware"):
                continue
            codes = sector.get("codes") or ([sector.get("code")] if sector.get("code") else [])
            cached = _US_INDUSTRY_STOCK_CACHE.get((tuple(str(code) for code in codes), "marketcap"))
            if cached:
                for stock in cached["data"].get("items", []):
                    if isinstance(stock, dict):
                        by_symbol.setdefault(stock.get("symbol"), dict(stock))
    ranking = _featured_rank_identities()
    featured = {}
    for group, wanted in (wanted_groups or _FEATURED_INDUSTRY_STOCKS).items():
        selected = []
        for symbol, exchange in wanted.items():
            stock = by_symbol.get(symbol)
            identity = _featured_identity(stock, symbol, exchange)
            if identity is None:
                identity = _featured_identity(ranking.get(symbol), symbol, exchange)
            with _FEATURED_IDENTITY_LOCK:
                if identity is None:
                    identity = _FEATURED_IDENTITIES.get(symbol)
                lookup = (identity is None and resolve_missing
                          and time.monotonic() >= _FEATURED_RETRY_AT.get(symbol, 0))
                if lookup:
                    _FEATURED_RETRY_AT[symbol] = time.monotonic() + 300
            if lookup:
                # Background membership worker only; never per browser request.
                try:
                    record = _call_once("usa20100", {
                        "stex_tp": exchange,
                        "stk_cd": _kiwoom_fe_symbol(symbol, exchange),
                    })
                    if str(record.get("stk_cd") or "").strip().upper() == symbol:
                        identity = _featured_identity({
                            "symbol": symbol, "exchange": exchange,
                            "name": record.get("stk_nm") or record.get("stk_enm"),
                        }, symbol, exchange)
                except Exception:
                    identity = None
            if identity is None:
                continue
            with _FEATURED_IDENTITY_LOCK:
                _FEATURED_IDENTITIES[symbol] = identity
            if _featured_identity(stock, symbol, exchange):
                selected.append(stock)
            else:
                selected.append({**identity,
                                 "issuer_key": _issuer_key(symbol, "", identity["name"])})
        featured[group] = selected
    caps = _featured_caps()
    if caps:
        for group, selected in featured.items():
            featured[group] = [
                {**stock, "market_cap_usd": caps[stock.get("symbol")]}
                if caps.get(stock.get("symbol")) and stock.get("market_cap_usd") != caps[stock.get("symbol")]
                else stock
                for stock in selected
            ]
    return featured


# Heatmap stocks are chosen once a day by trading value (owner decision 2026-12-04).
# The day turns at 09:00 KST, inside the quiet gap after US after-hours, so the
# previous session's trading value is final. The list is kept in a file so a
# restart keeps the same stocks (and the same quote subscriptions) all day.
_DAILY_PICKS_PATH = Path("/var/lib/gaemigtp-news/us-industry-daily-picks.json")
_DAILY_PICK_KST = ZoneInfo("Asia/Seoul")
_DAILY_PICK_HOUR = 9
_DAILY_PICK_KEEP = 12
_DAILY_PICK_RETRY_SECONDS = 300
_DAILY_PICK_LOCK = threading.Lock()
_DAILY_PICKS = {"day": None, "items": {}, "retry_at": 0.0}


def _daily_pick_day(now=None):
    local = (now or datetime.now(timezone.utc)).astimezone(_DAILY_PICK_KST)
    day = local.date()
    return (day if local.hour >= _DAILY_PICK_HOUR else day - timedelta(days=1)).isoformat()


def _read_daily_picks(path=None):
    path = path or _DAILY_PICKS_PATH
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 512000:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("day"), str) or not isinstance(data.get("items"), dict):
        return None
    items = {key: [dict(row) for row in rows if isinstance(row, dict)]
             for key, rows in data["items"].items() if isinstance(key, str) and isinstance(rows, list)}
    return {"day": data["day"], "items": items}


def _write_daily_picks(day, items, path=None):
    path = path or _DAILY_PICKS_PATH
    if not path.parent.is_dir() or path.is_symlink():
        return
    payload = {"schema_version": 1, "sort": "trading_value", "day": day,
               "saved_at": datetime.now(timezone.utc).isoformat(), "items": items}
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=str(path.parent),
                                         prefix=".us-industry-picks-", delete=False) as handle:
            temp_name = handle.name
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None and os.path.exists(temp_name):
            os.unlink(temp_name)


def _get_daily_value_picks(source, *, now=None, fetch=None, path=None):
    """{industry key: stocks in trading-value order}, fixed for one pick day.

    A sector whose lookup fails keeps the previous day's stocks; if every lookup
    fails the previous list is used and the pick is retried a few minutes later.
    """
    day = _daily_pick_day(now)
    fetch = fetch or (lambda key: _get_us_industry_stocks(key, "value", sector_map=source))
    with _DAILY_PICK_LOCK:
        if _DAILY_PICKS["day"] == day:
            return _DAILY_PICKS["items"]
        saved = _read_daily_picks(path)
        if saved and saved["day"] == day:
            _DAILY_PICKS.update(day=day, items=saved["items"])
            return saved["items"]
        previous = _DAILY_PICKS["items"] or (saved or {}).get("items") or {}
        if time.monotonic() < _DAILY_PICKS["retry_at"]:
            return previous
        picks, fresh = {}, 0
        for item in source.get("items", []):
            if not isinstance(item, dict) or not (item.get("codes") or item.get("code")):
                continue
            key = str(item.get("key") or "")
            try:
                rows = (fetch(key) or {}).get("items") or []
            except Exception:
                rows = []
            rows = [dict(row) for row in rows if isinstance(row, dict)][:_DAILY_PICK_KEEP]
            if rows:
                picks[key] = rows
                fresh += 1
            elif previous.get(key):
                picks[key] = previous[key]
        if not fresh:
            _DAILY_PICKS["retry_at"] = time.monotonic() + _DAILY_PICK_RETRY_SECONDS
            return previous
        _write_daily_picks(day, picks, path)
        _DAILY_PICKS.update(day=day, items=picks, retry_at=0.0)
        return picks


# Market cap for every fixed heatmap slot (owner decision 2026-12-16, for a
# market-cap treemap). Read once per pick day (09:00 KST, after the previous
# session is final) by the 30-minute background membership check, one
# read-only usa20100 call per stock, and kept in a file so a restart keeps the
# same sizes all day. Browser requests only read the saved values.
_FEATURED_CAPS_PATH = Path("/var/lib/gaemigtp-news/us-industry-featured-caps.json")
_FEATURED_CAP_LOCK = threading.Lock()
_FEATURED_CAPS = {"loaded": False, "day": None, "caps": {}, "done": set()}


def _featured_approved():
    from backend.providers.sector_map_registry import US_MAP_EXCLUDED_SYMBOLS
    return {symbol: exchange for group in _FEATURED_INDUSTRY_STOCKS.values()
            for symbol, exchange in group.items() if symbol not in US_MAP_EXCLUDED_SYMBOLS}


def _valid_cap(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 < value < 1e15


def _read_featured_caps(path=None):
    path = path or _FEATURED_CAPS_PATH
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 64000:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or not isinstance(data.get("day"), str)
            or not isinstance(data.get("caps"), dict)):
        return None
    approved = _featured_approved()
    caps = {symbol: float(value) for symbol, value in data["caps"].items()
            if symbol in approved and _valid_cap(value)}
    done = {symbol for symbol in data.get("done") or [] if symbol in caps}
    return {"day": data["day"], "caps": caps, "done": done}


def _write_featured_caps(day, caps, done, path=None):
    path = path or _FEATURED_CAPS_PATH
    if not path.parent.is_dir() or path.is_symlink():
        return
    payload = {"schema_version": 1, "source": "kiwoom:usa20100", "day": day,
               "saved_at": datetime.now(timezone.utc).isoformat(),
               "caps": caps, "done": sorted(done)}
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=str(path.parent),
                                         prefix=".us-industry-caps-", delete=False) as handle:
            temp_name = handle.name
            json.dump(payload, handle, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None and os.path.exists(temp_name):
            os.unlink(temp_name)


def _load_featured_caps_locked(path=None):
    if not _FEATURED_CAPS["loaded"]:
        _FEATURED_CAPS["loaded"] = True
        saved = _read_featured_caps(path)
        if saved:
            _FEATURED_CAPS.update(saved)


def _featured_caps(path=None):
    """Saved market caps (USD) for the fixed slots; never calls Kiwoom."""
    with _FEATURED_CAP_LOCK:
        _load_featured_caps_locked(path)
        return dict(_FEATURED_CAPS["caps"])


def _fetch_featured_cap(symbol, exchange):
    from backend.providers.kiwoom_us_industries import _call_once, _number
    record = _call_once("usa20100", {"stex_tp": exchange,
                                     "stk_cd": _kiwoom_fe_symbol(symbol, exchange)})
    if str(record.get("stk_cd") or "").strip().upper() != symbol:
        return None
    venue = str(record.get("stex_tp") or "").strip().upper()
    if venue and venue != exchange:
        return None
    cap = _number(record.get("mac"))
    return cap * 1000 if cap is not None and _valid_cap(cap * 1000) else None


_FEATURED_CAP_THREAD = {"running": False}


def _start_featured_cap_refresh():
    """Run the cap reads on their own thread so live-quote membership is not delayed."""
    with _FEATURED_CAP_LOCK:
        if _FEATURED_CAP_THREAD["running"]:
            return False
        _FEATURED_CAP_THREAD["running"] = True

    def runner():
        try:
            _refresh_featured_caps()
        except Exception:
            pass
        finally:
            with _FEATURED_CAP_LOCK:
                _FEATURED_CAP_THREAD["running"] = False

    threading.Thread(target=runner, name="featured-caps", daemon=True).start()
    return True


def _refresh_featured_caps(*, now=None, fetch=None, path=None):
    """Background membership worker only; never per browser request.

    The first pass of a pick day reads the registered slots; later passes that day
    read only the ones that failed. A failed read keeps the previous value.
    """
    day = _daily_pick_day(now)
    approved = _featured_approved()
    with _FEATURED_CAP_LOCK:
        _load_featured_caps_locked(path)
        same_day = _FEATURED_CAPS["day"] == day
        done = set(_FEATURED_CAPS["done"]) if same_day else set()
        todo = [(symbol, exchange) for symbol, exchange in approved.items() if symbol not in done]
    if not todo:
        return
    fetch = fetch or _fetch_featured_cap
    fresh = {}
    for symbol, exchange in todo:
        try:
            cap = fetch(symbol, exchange)
        except Exception:
            cap = None
        if _valid_cap(cap):
            fresh[symbol] = float(cap)
    if not fresh:
        return
    with _FEATURED_CAP_LOCK:
        caps = {**_FEATURED_CAPS["caps"], **fresh}
        done = done | set(fresh)
        _FEATURED_CAPS.update(day=day, caps=caps, done=done)
    _write_featured_caps(day, caps, done, path)


_REGISTERED_MAP_LEGACY_RETRY = 0.0


def _get_us_industry_map_with_stocks(view="legacy", *, resolve_featured=False):
    global _REGISTERED_MAP_LEGACY_RETRY
    from backend.providers.sector_map_registry import load_registry, us_roster, US_MAP_EXCLUDED_SYMBOLS
    registered = load_registry() if view == "heatmap" else None
    roster = us_roster(registered) if registered else None
    # Registered symbols/exchanges/caps have already been verified in the
    # persisted master. A retired Kiwoom industry-code lookup must not block
    # the new map or its existing quote subscriptions.
    if roster and time.monotonic() < _REGISTERED_MAP_LEGACY_RETRY:
        source = {"ok":True,"items":[],"market":"us","source":"registered-11-sector-v2"}
    else:
        try:
            source = _get_us_industry_map(view)
        except Exception:
            if not roster: raise
            _REGISTERED_MAP_LEGACY_RETRY = time.monotonic() + 300
            source = {"ok":True,"items":[],"market":"us","source":"registered-11-sector-v2"}
    registry_only = bool(roster) and not source.get("items")
    limit = 3
    result = dict(source)
    result["items"] = []
    daily_picks = {}
    def add_stocks(item):
        if not isinstance(item, dict):
            return None
        row = dict(item)
        candidate_limit = 4 if view == "heatmap" and row.get("key") in ("biotech", "software", "communication") else limit
        row["stocks"] = [dict(stock) for stock in item.get("stocks", [])[:candidate_limit]]
        if not row["stocks"] and daily_picks.get(row.get("key")):
            row["stocks"] = [dict(stock) for stock in daily_picks[row["key"]][:candidate_limit]]
        if not row["stocks"] and (row.get("codes") or row.get("code")):
            try:
                stock_result = _get_us_industry_stocks(str(row.get("key") or ""), "marketcap", sector_map=source)
                row["stocks"] = stock_result.get("items", [])[:candidate_limit]
            except Exception as exc:
                row["stocks_error"] = _safe_industry_error(exc)
        if view == "heatmap" and row.get("key") == "software":
            # One cached official lookup for the requested ANT slot; no fixed quote.
            key = ("anthropic", "marketcap")
            now = time.monotonic()
            with _US_INDUSTRY_CACHE_LOCK:
                cached = _US_INDUSTRY_STOCK_CACHE.get(key)
            if cached and now < cached["expires_at"]:
                anthropic = cached["data"]
            else:
                from backend.providers.kiwoom_us_industries import fetch_us_anthropic_stock
                try:
                    anthropic = fetch_us_anthropic_stock()
                except Exception:
                    anthropic = cached["data"] if cached else None
                with _US_INDUSTRY_CACHE_LOCK:
                    _US_INDUSTRY_STOCK_CACHE[key] = {
                        "expires_at": now + _US_INDUSTRY_STOCK_TTL, "data": anthropic,
                    }
            if anthropic and not any(str(stock.get("symbol", "")).upper().split(".")[0] == "ANT"
                                     for stock in row["stocks"]):
                row["stocks"].append(dict(anthropic))
        if view == "heatmap" and row.get("key") == "communication":
            # One cached official lookup for the requested SPCX slot; no fixed quote.
            # The frontend's own market-cap sort then naturally ranks it ahead of
            # whichever existing candidate is smallest -- no manual slot override.
            key = ("spacex", "marketcap")
            now = time.monotonic()
            with _US_INDUSTRY_CACHE_LOCK:
                cached = _US_INDUSTRY_STOCK_CACHE.get(key)
            if cached and now < cached["expires_at"]:
                spacex = cached["data"]
            else:
                from backend.providers.kiwoom_us_industries import fetch_us_spacex_stock
                try:
                    spacex = fetch_us_spacex_stock()
                except Exception:
                    spacex = cached["data"] if cached else None
                with _US_INDUSTRY_CACHE_LOCK:
                    _US_INDUSTRY_STOCK_CACHE[key] = {
                        "expires_at": now + _US_INDUSTRY_STOCK_TTL, "data": spacex,
                    }
            if spacex and not any(str(stock.get("symbol", "")).upper().split(".")[0] == "SPCX"
                                   for stock in row["stocks"]):
                row["stocks"].append(dict(spacex))
        return row

    def get_bitcoin_stocks():
        from backend.providers.kiwoom_us_industries import fetch_us_bitcoin_related_stocks
        key = ("bitcoin_related", "marketcap")
        now = time.monotonic()
        with _US_INDUSTRY_CACHE_LOCK:
            cached = _US_INDUSTRY_STOCK_CACHE.get(key)
        if cached and now < cached["expires_at"]:
            bitcoin_stocks = cached["data"]
        else:
            try:
                bitcoin_stocks = fetch_us_bitcoin_related_stocks()
                if not bitcoin_stocks and cached and cached["data"]:
                    bitcoin_stocks = cached["data"]
                with _US_INDUSTRY_CACHE_LOCK:
                    _US_INDUSTRY_STOCK_CACHE[key] = {
                        "expires_at": time.monotonic() + (_US_INDUSTRY_STOCK_TTL if bitcoin_stocks else 60),
                        "data": bitcoin_stocks,
                    }
            except Exception:
                bitcoin_stocks = cached["data"] if cached else []
        return [stock for stock in bitcoin_stocks if str(stock.get("symbol") or "").upper().split(".")[0] != "HOOD"]

    # Kiwoom's existing 0.22s global call interval still bounds call starts.
    if view == "heatmap" and not registry_only:
        with ThreadPoolExecutor(max_workers=5) as pool:
            etf_future = pool.submit(_get_us_industry_etf_quotes)
            bitcoin_future = pool.submit(get_bitcoin_stocks)
            # Today's trading-value picks (read from file; Kiwoom only once a day),
            # overlapping the ETF and bitcoin reads.
            try:
                daily_picks = _get_daily_value_picks(source)
            except Exception:
                daily_picks = {}
            result["items"] = [row for row in pool.map(add_stocks, source.get("items", [])) if row]
            bitcoin_stocks = bitcoin_future.result()
            etf_quotes = etf_future.result()
        result["items"].append({"key": "bitcoin_related", "name": "비트코인 관련 종목",
                                "stocks": bitcoin_stocks, "source": "kiwoom:usa20100"})
        result["etf_quotes"] = etf_quotes
        from backend.kis_broadcast_sector_etfs import snapshot as proxy_snapshot, header_snapshot
        result["proxy_etf_quotes"] = proxy_snapshot()
        result["sector_etf_header"] = header_snapshot()
    elif not registry_only:
        result["items"] = [row for row in map(add_stocks, source.get("items", [])) if row]
    if registry_only:
        # Same existing ETF snapshots are independent from catalog metadata.
        try: result["etf_quotes"]=_get_us_industry_etf_quotes()
        except Exception: result["etf_quotes"]=[]
        from backend.kis_broadcast_sector_etfs import snapshot as proxy_snapshot, header_snapshot
        result["proxy_etf_quotes"]=proxy_snapshot()
        result["sector_etf_header"]=header_snapshot()
    if view == "heatmap":
        # The visible broadcast map retains the original owner-approved display groups.
        # The separate registered 11-sector catalog remains available for classification.
        legacy_featured = _get_featured_stock_rows(result["items"], resolve_missing=resolve_featured)
        from backend.providers.sector_map_registry import us_legacy_cap_reference
        cap_ref=us_legacy_cap_reference()
        ref_names={"KO":"코카콜라","LNG":"셰니어 에너지","VRT":"버티브 홀딩스"}
        for key, wanted in _FEATURED_INDUSTRY_STOCKS.items():
            rows=legacy_featured.get(key,[])
            for symbol,exchange in wanted.items():
                cap=cap_ref.get("caps",{}).get(symbol)
                if not _valid_cap(cap):continue
                index=next((i for i,row in enumerate(rows) if row.get("symbol")==symbol),None)
                row=dict(rows[index]) if index is not None else {"symbol":symbol,"name":ref_names[symbol],"exchange":exchange}
                if not _valid_cap(row.get("market_cap_usd")):
                    row.update(market_cap_usd=cap,market_cap_source="registered-selection",market_cap_as_of=cap_ref["as_of"])
                if index is None:rows.append(row)
                else:rows[index]=row
            legacy_featured[key]=rows
        featured = _get_featured_stock_rows(result["items"], wanted_groups=roster) if roster else legacy_featured
        for row in result["items"]:
            if row.get("key") in legacy_featured:
                row["featured_stocks"] = legacy_featured[row["key"]]
        if roster:
            existing_keys={row.get("key") for row in result["items"]}
            for key, stocks in legacy_featured.items():
                if key not in existing_keys:
                    result["items"].append({"key":key,"name":key,"stocks":[],"featured_stocks":stocks})
        if roster:
            caps = _featured_caps()
            # Preserve the original Bitcoin related-company widget separately from the eleven-sector master.
            names={"MSTR":"스트래티지","COIN":"코인베이스 글로벌","IREN":"아이렌"}
            btc=next((row for row in result["items"] if row.get("key")=="bitcoin_related"),None)
            if btc is None:
                btc={"key":"bitcoin_related","name":"비트코인 관련 종목","stocks":[]}
                result["items"].append(btc)
            known_btc={r["symbol"]:r for r in btc.get("stocks",[]) + legacy_featured.get("bitcoin_related",[]) if isinstance(r,dict) and r.get("symbol") in names}
            bitcoin_rows=[]
            for symbol,exchange in _FEATURED_INDUSTRY_STOCKS["bitcoin_related"].items():
                row=dict(known_btc.get(symbol) or {"symbol":symbol,"name":names[symbol],"exchange":exchange})
                cap=caps.get(symbol) or row.get("market_cap_usd")
                if _valid_cap(cap):row["market_cap_usd"]=cap
                bitcoin_rows.append(row)
            btc["featured_stocks"]=bitcoin_rows
            btc["stocks"]=[row for row in btc.get("stocks",[]) if row.get("symbol") in names]
            for group in registered["groups"]:
                known = {r["symbol"]:r for r in featured.get(group["key"],[])}
                rows=[]
                for saved in group["US"]:
                    symbol=saved["ticker"]
                    if symbol not in roster[group["key"]]:
                        continue
                    row=known.get(symbol) or {"symbol":symbol,"name":saved["name"],"exchange":saved["exchange"]}
                    cap=caps.get(symbol) or row.get("market_cap_usd")
                    if not _valid_cap(cap):
                        # This is the verified, dated source cap used to select
                        # the representative; never use it as a trade quote.
                        cap=saved["market_cap"]
                        row={**row,"market_cap_source":"registered-selection","market_cap_as_of":registered["as_of"]}
                    rows.append({**row,"market_cap_usd":cap})
                featured[group["key"]]=rows
            # Same existing heatmap response/quote pathway; legacy source rows
            # are retained only for old clients until the frontend switches.
            result["broad_sector_version"]="registered-11-sector-v2"
            result["broad_sectors"]=[
                {"key":group["key"],"name":group["label"],"etf":group["us_etf"],
                 "stocks":featured.get(group["key"],[])}
                for group in registered["groups"]]
    if view == "heatmap":
        for row in result["items"]:
            excluded = US_MAP_EXCLUDED_SYMBOLS | ({"HOOD"} if row.get("key") == "bitcoin_related" else set())
            for field in ("stocks", "featured_stocks"):
                if field in row:
                    row[field] = [stock for stock in row[field] if str(stock.get("symbol") or "").upper().split(".")[0] not in excluded]
    # Reuse today's already-verified tick rates; never replace them with a
    # vendor percentage calculated from a different regular-close session.
    from backend.us_quote_change import _session_open, _target
    now = datetime.now(timezone.utc)
    session_key = _target(now)[0].isoformat()
    session_open = _session_open(now)
    from backend.us_quote_change import validated_change
    with _QQQ_LOCK:
        current_quotes = [dict(quote) for quote in
                          list(_INDUSTRY_QUOTES.values()) + list(_TOP20_QUOTES.values())]
    confirmed = {}
    if session_open:
        now_ms = int(now.timestamp() * 1000)
        for quote in current_quotes:
            symbol = quote.get("symbol")
            price = quote.get("price")
            stamp = quote.get("received_at_ms")
            if (not isinstance(symbol, str)
                    or quote.get("reference_close_session") != session_key
                    or type(price) not in (int, float)
                    or not math.isfinite(price) or price <= 0
                    or type(stamp) is not int or stamp <= 0 or stamp > now_ms + 5000):
                continue
            percent = quote.get("change_pct")
            close_date = quote.get("reference_close_date")
            if (type(percent) not in (int, float) or not math.isfinite(percent)
                    or close_date != session_key):
                exchange = quote.get("exchange")
                if exchange in ("NY", "ND", "NA"):
                    percent, close_date = validated_change(
                        symbol, exchange, price, now=now
                    )
                    if (type(percent) in (int, float) and math.isfinite(percent)
                            and close_date == session_key):
                        quote["change_pct"] = percent
                        quote["reference_close_date"] = close_date
                    else:
                        quote["change_pct"] = None
                        quote["reference_close_date"] = None
                else:
                    quote["change_pct"] = None
                    quote["reference_close_date"] = None
            previous = confirmed.get(symbol)
            if not previous or stamp >= previous.get("received_at_ms", 0):
                confirmed[symbol] = quote
    # Keep the official usa23000 industry return on each sector row.
    # The verified quote fallback below applies to constituent stocks only.
    overlaid = set()
    for row in result["items"] + result.get("broad_sectors", []):
        for stock in row.get("stocks", []) + row.get("featured_stocks", []):
            if id(stock) in overlaid:
                continue
            overlaid.add(id(stock))
            symbol = str(stock.get("symbol") or "").upper().split(".")[0]
            if symbol in _TARGETED_LIVE_STOCKS:
                quote = confirmed.get(symbol) or _targeted_live_quote(symbol) or _us_close_get(
                    symbol, exchange=stock.get("exchange")
                )
            else:
                quote = _us_close_get(symbol, exchange=stock.get("exchange")) or confirmed.get(symbol)
            if quote:
                quote = _display_kiwoom_rate(quote)
                stock["change_pct"] = quote["change_pct"]
                stock["reference_close_date"] = quote.get("reference_close_date")
                if type(quote.get("price")) in (int, float) and quote["price"] > 0:
                    stock["price"] = quote["price"]
                    stock["received_at_ms"] = quote.get("received_at_ms")
                    stock["stale"] = quote.get("stale", False)
                    stock["source"] = quote.get("source")
                if quote.get("market_session"):
                    stock["market_session"] = quote["market_session"]
                    stock["close_display_until_ms"] = quote.get("close_display_until_ms")

            else:
                stock["change_pct"] = None
                price, exchange = stock.get("price"), stock.get("exchange")
                if type(price) in (int, float) and 0 < price < 10000000 and exchange in ("ND", "NY", "NA"):
                    # The current price was already supplied by Kiwoom with the industry map.
                    # Use the available Kiwoom after-hours close without another provider request.
                    percent, close_date = _validated_snapshot_change(symbol, exchange, price)
                    stock["change_pct"] = percent
                    stock["reference_close_date"] = close_date
    result["sort"] = "trading_value" if daily_picks else "marketcap"
    if daily_picks:
        result["picked_day"] = _DAILY_PICKS.get("day")
    return result


def get_us_industry_stock_symbols():
    """Restore the original map's existing dedicated quote roster only."""
    _start_featured_cap_refresh()
    return {**_TARGETED_LIVE_STOCKS, **_featured_approved()}


def get_us_etf_symbols():
    """Return the fixed, verified exchange mapping for the fourteen industry ETFs.

    Their listing venues are stable. Resolving them through usa10104 on every
    WebSocket reconnect caused the dedicated ETF subscription to fail; do not
    make a full-market exchange-list request just to register these symbols.
    """
    from backend.providers.kiwoom_us_industries import ETF_TICKERS

    exchanges = {
        "IBIT": "ND",
        "SOXX": "ND",
        "XBI": "NY",
        "XLB": "NY",
        "XLC": "NY",
        "XLE": "NY",
        "XLF": "NY",
        "XLI": "NY",
        "XLK": "NY",
        "XLP": "NY",
        "XLRE": "NY",
        "XLU": "NY",
        "XLV": "NY",
        "XLY": "NY",
    }
    if set(exchanges) != set(ETF_TICKERS):
        raise RuntimeError("industry_etf_exchange_map_incomplete")
    return {symbol: exchanges[symbol] for symbol in sorted(ETF_TICKERS)}


ADDRESS = "127.0.0.1"
PORT = 8765
ALLOWED_ORIGINS = {
    "https://gaemi-gtp.onrender.com",
    "https://gaemigtp.com",
    "https://www.gaemigtp.com",
    "https://gaemigtp-news.pages.dev",
    "https://gaemigtp-main.pages.dev",
    "https://github-pages-preview.gaemigtp-main.pages.dev",
}
SYMBOL = re.compile(r"[A-Z][A-Z0-9.-]{0,14}\Z")

_QQQ_LOCK = threading.Lock()
_QQQ_CHANGED = threading.Condition(_QQQ_LOCK)
_QQQ_QUOTE = None
_TOP20_SYMBOLS = frozenset()
_INDUSTRY_SYMBOLS = frozenset()
_ETF_SYMBOLS = frozenset()
_CLOSE_EXCHANGES = {}
_TOP20_QUOTES = {}
_INDUSTRY_QUOTES = {}
_ETF_QUOTES = {}
_MARKET_WIDGET_QUOTES = {}
_MARKET_WIDGET_REST_LOCK = threading.Lock()
_MARKET_WIDGET_REST_CACHE = {}
_MARKET_WIDGET_REST_MAX_AGE_MS = 30 * 60 * 1000
_QQQ_WS_CLIENTS = threading.BoundedSemaphore(48)
_NIGHT_FUTURES_LOCK = threading.Lock()
_NIGHT_FUTURES_STATE = {
    "connected": False, "status": "waiting", "symbol": "",
    "price": None, "change_pct": None, "received_at_ms": 0,
}


def _publish_night_futures(update):
    """Keep only the latest public KIS quote and connection state in memory."""
    if not isinstance(update, dict):
        return
    allowed = {
        "connected", "status", "symbol", "price", "change_pct",
        "received_at_ms", "time", "last_volume", "accumulated_volume",
        "best_ask", "best_bid", "ask_quantity", "bid_quantity", "source",
    }
    clean = {key: value for key, value in update.items() if key in allowed}
    with _NIGHT_FUTURES_LOCK:
        _NIGHT_FUTURES_STATE.update(clean)


def _night_futures_snapshot():
    with _NIGHT_FUTURES_LOCK:
        quote = dict(_NIGHT_FUTURES_STATE)
    received = quote.get("received_at_ms")
    quote["stale"] = (
        not quote.get("connected")
        or not isinstance(received, int)
        or received <= 0
        or int(time.time() * 1000) - received > 30000
    )
    return quote
_QQQ_STALE_MS = 25000
_QQQ_REST_STALE_MS = 65000
_QQQ_REST_CACHE_LOCK = threading.Lock()
_QQQ_REST_CACHE = {"expires_at": 0.0, "data": None}
_QQQ_REST_TTL = 60
_QQQ_REST_RETRY_TTL = 15
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


# Closed-session quote fallback preserves the latest completed-session baseline.
# Last *verified regular-session trade*, not the official closing-auction price.
# This record is shared by the two read-only US quote API processes and survives
# a service restart. Only public prices/rates are stored, never credentials.
_US_CLOSE_NY = ZoneInfo("America/New_York")
_US_CLOSE_FILE = Path("/var/lib/gaemigtp-news/us-regular-last-verified.json")
_US_CLOSE_LOCK_FILE = Path("/var/lib/gaemigtp-news/us-regular-last-verified.lock")
_US_CLOSE_LOCK = threading.RLock()
_US_CLOSE_CACHE = {"day": "", "items": {}}
_US_CLOSE_LAST_SAVE = 0.0
_US_CLOSE_LAST_READ = 0.0
_US_AFTER_HOURS_DIRTY = False
_US_CLOSE_MAX_BYTES = 200000


def _us_market_holidays(year):
    """NYSE full-day holidays, including observed fixed-date holidays."""
    def observed(month, day):
        value = date(year, month, day)
        if value.weekday() == 5:
            return value - timedelta(days=1)
        if value.weekday() == 6:
            return value + timedelta(days=1)
        return value

    def nth_weekday(month, weekday, number):
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (number - 1))

    def last_weekday(month, weekday):
        last = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
        return last - timedelta(days=(last.weekday() - weekday) % 7)

    # Gregorian Easter calculation; NYSE is closed on Good Friday.
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f, g = divmod(b + 8, 25)
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    easter_month = (h + l - 7 * m + 114) // 31
    easter_day = ((h + l - 7 * m + 114) % 31) + 1
    easter = date(year, easter_month, easter_day)

    holidays = {
        observed(1, 1), nth_weekday(1, 0, 3), nth_weekday(2, 0, 3),
        easter - timedelta(days=2), last_weekday(5, 0),
        observed(7, 4), nth_weekday(9, 0, 1),
        nth_weekday(11, 3, 4), observed(12, 25),
    }
    if year >= 2022:
        holidays.add(observed(6, 19))
    return holidays


def _is_us_market_holiday(day):
    # Include adjacent years because New Year's Day can be observed on Dec 31.
    return any(day in _us_market_holidays(year)
               for year in range(day.year - 1, day.year + 2))


def _us_close_phase(now=None):
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(_US_CLOSE_NY)
    minute = local.hour * 60 + local.minute
    if 20 * 60 <= minute < 21 * 60:
        return "none", local.date().isoformat()
    session_day = (local.date() + timedelta(days=1)
                   if minute >= 21 * 60 else local.date())
    if session_day.weekday() >= 5 or _is_us_market_holiday(session_day):
        return "none", session_day.isoformat()
    if 9 * 60 + 30 <= minute < 16 * 60:
        return "capture", session_day.isoformat()
    return "extended", session_day.isoformat()


def _last_completed_us_session(now=None):
    from backend.us_quote_change import _completed_session
    return _completed_session(now or datetime.now(timezone.utc))


def _validated_snapshot_change(symbol, exchange, price, *, now=None, snapshot_at=None):
    from backend.us_quote_change import _session_open, validated_change

    now = now or datetime.now(timezone.utc)
    if not _session_open(now):
        return None, None
    if snapshot_at is not None and (
        not isinstance(snapshot_at, datetime)
        or not _session_open(snapshot_at)
        or snapshot_at.astimezone(_US_CLOSE_NY).date() != now.astimezone(_US_CLOSE_NY).date()
    ):
        return None, None
    return validated_change(symbol, exchange, price, now=now)


def _us_close_read_disk():
    try:
        if (_US_CLOSE_FILE.is_symlink() or not _US_CLOSE_FILE.is_file()
                or _US_CLOSE_FILE.stat().st_size > _US_CLOSE_MAX_BYTES):
            return None
        data = json.loads(_US_CLOSE_FILE.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or not isinstance(data.get("day"), str)
                or not isinstance(data.get("items"), dict)
                or len(data["items"]) > 180):
            return None
        return data
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def _us_close_trim():
    # Keep the existing on-disk schema bound as ranking membership changes.
    items = _US_CLOSE_CACHE["items"]
    for symbol in sorted(items, key=lambda s: int(items[s].get("observed_at_ms") or 0))[:max(0, len(items) - 180)]:
        del items[symbol]


def _merge_after_hours_trades(records):
    if not isinstance(records, dict):
        return
    history = _US_CLOSE_CACHE.setdefault("after_hours", {})
    for day, trades in records.items():
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            continue
        if not isinstance(trades, dict):
            continue
        session = history.setdefault(day, {})
        for symbol, trade in trades.items():
            if (not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol)
                    or not isinstance(trade, list) or len(trade) != 2):
                continue
            stamp, price = trade
            if (type(stamp) is not int or type(price) not in (int, float)
                    or not math.isfinite(price) or not 0 < price < 10000000):
                continue
            saved = session.get(symbol)
            if saved is None or stamp >= saved[0]:
                session[symbol] = trade
        if len(session) > 180:
            for symbol in sorted(session, key=lambda key: session[key][0])[:-180]:
                del session[symbol]
    for day in sorted(history)[:-3]:
        del history[day]


def _remember_after_hours_trade(symbol, price, now):
    global _US_AFTER_HOURS_DIRTY
    local = now.astimezone(_US_CLOSE_NY)
    if not 16 <= local.hour < 20:
        return
    day = local.date().isoformat()
    with _US_CLOSE_LOCK:
        if not _US_CLOSE_CACHE["day"]:
            _US_CLOSE_CACHE["day"] = day
        _merge_after_hours_trades({day: {symbol: [int(now.timestamp() * 1000), price]}})
        _US_AFTER_HOURS_DIRTY = True
        if time.monotonic() - _US_CLOSE_LAST_SAVE >= 6:
            _us_close_save()


def _read_after_hours_trade(symbol, day):
    global _US_CLOSE_LAST_READ
    now = datetime.now(timezone.utc)
    with _US_CLOSE_LOCK:
        if _US_AFTER_HOURS_DIRTY and _us_close_phase(now)[0] == "none":
            if time.monotonic() - _US_CLOSE_LAST_SAVE >= 6:
                _us_close_save()
        if time.monotonic() - _US_CLOSE_LAST_READ >= 3:
            _us_close_merge(_us_close_read_disk())
            _US_CLOSE_LAST_READ = time.monotonic()
        trade = _US_CLOSE_CACHE.get("after_hours", {}).get(day, {}).get(symbol)
        return trade[1] if trade else None


def _us_close_merge(incoming):
    global _US_CLOSE_CACHE
    if not isinstance(incoming, dict) or not isinstance(incoming.get("items"), dict):
        return
    incoming_day = incoming.get("day")
    try:
        incoming_date = datetime.strptime(incoming_day, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return
    _merge_after_hours_trades(incoming.get("after_hours"))
    current_day = _US_CLOSE_CACHE.get("day") or ""
    try:
        current_date = datetime.strptime(current_day, "%Y-%m-%d").date() if current_day else None
    except ValueError:
        current_date = None
    # Keep the newest saved trading session across restarts and calendar days.
    if current_date is not None and incoming_date < current_date:
        return
    if current_date is None or incoming_date > current_date:
        for item in _US_CLOSE_CACHE["items"].values():
            item.setdefault("record_day", current_day)
        _US_CLOSE_CACHE["day"] = incoming_day
    for symbol, item in incoming["items"].items():
        if not SYMBOL.fullmatch(str(symbol)) or not isinstance(item, dict):
            continue
        old = _US_CLOSE_CACHE["items"].get(symbol)
        if (old is None or
                int(item.get("observed_at_ms") or 0) > int(old.get("observed_at_ms") or 0) or
                (item.get("observed_at_ms") == old.get("observed_at_ms") and
                 item.get("change_basis") == "regular_close" and old.get("change_basis") != "regular_close")):
            _US_CLOSE_CACHE["items"][symbol] = {"record_day": incoming_day, **item}
    _us_close_trim()


def _us_close_save():
    global _US_CLOSE_LAST_SAVE, _US_AFTER_HOURS_DIRTY
    # Both the plain and TLS quote services use this same local file.
    try:
        fd = os.open(_US_CLOSE_LOCK_FILE, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            _us_close_merge(_us_close_read_disk())
            payload = json.dumps(_US_CLOSE_CACHE, separators=(",", ":"), ensure_ascii=True)
            if len(payload) > _US_CLOSE_MAX_BYTES:
                return
            tmp_name = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", prefix=".us-regular-",
                    suffix=".tmp", dir=str(_US_CLOSE_FILE.parent), delete=False
                ) as tmp:
                    tmp_name = tmp.name
                    os.chmod(tmp_name, 0o600)
                    tmp.write(payload)
                    tmp.flush()
                    os.fsync(tmp.fileno())
                os.replace(tmp_name, _US_CLOSE_FILE)
            finally:
                if tmp_name and os.path.exists(tmp_name):
                    os.unlink(tmp_name)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        _US_CLOSE_LAST_SAVE = time.monotonic()
        _US_AFTER_HOURS_DIRTY = False
    except OSError:
        # A write failure may not interrupt the live Kiwoom quote stream.
        pass


def _us_close_remember(quote, now=None):
    global _US_CLOSE_CACHE
    now = now or datetime.now(timezone.utc)
    phase, day = _us_close_phase(now)
    if phase == "none" or not isinstance(quote, dict):
        return False
    symbol, price = quote.get("symbol"), quote.get("price")
    pct = quote.get("change_pct")
    reference_date = quote.get("reference_close_date")
    stamp = quote.get("received_at_ms")
    from backend.us_quote_change import _target
    session_key = _target(now)[0].isoformat()
    reference_session = quote.get("reference_close_session") or session_key
    if (not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol)
            or type(price) not in (float, int) or not math.isfinite(price)
            or not 0 < price < 10000000
            or (pct is not None and (
                type(pct) not in (float, int) or not math.isfinite(pct)
                or not -100 < pct < 10000
            ))
            or (pct is None and reference_date not in (None, session_key))
            or (pct is not None and reference_date != session_key)
            or reference_session != session_key
            or type(stamp) is not int or stamp <= 0
            or stamp > int(now.timestamp() * 1000) + 5000):
        return False
    observed = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    observed_phase, observed_session_day = _us_close_phase(observed)
    if observed_phase == "none" or observed_session_day != day:
        return False
    exchange = quote.get("exchange")
    safe = {
        "symbol": symbol, "price": float(price),
        "change_pct": float(pct) if pct is not None else None,
        "reference_close_date": reference_date,
        "reference_close_session": session_key,
        "change_basis": "regular_close",
        "received_at_ms": stamp, "observed_at_ms": stamp,
        "extended": phase != "capture", "record_day": day,
        "exchange": exchange if exchange in ("NY", "ND", "NA") else None,
    }
    with _US_CLOSE_LOCK:
        if _US_CLOSE_CACHE["day"] != day:
            for item in _US_CLOSE_CACHE["items"].values():
                item.setdefault("record_day", _US_CLOSE_CACHE["day"])
            _US_CLOSE_CACHE["day"] = day
        previous = _US_CLOSE_CACHE["items"].get(symbol)
        if previous and int(previous.get("observed_at_ms") or 0) > stamp:
            return False
        _US_CLOSE_CACHE["items"][symbol] = safe
        _us_close_trim()
        if time.monotonic() - _US_CLOSE_LAST_SAVE >= 6:
            _us_close_save()
    return True


def _us_close_get(symbol, now=None, exchange=None):
    global _US_CLOSE_LAST_READ
    now = now or datetime.now(timezone.utc)
    phase, day = _us_close_phase(now)
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol):
        return None
    if phase == "none":
        return _last_session_close(symbol, exchange, now=now, wait=0)
    now_ms = int(now.timestamp() * 1000)
    from backend.us_quote_change import _target, validated_change
    session_key = _target(now)[0].isoformat()
    with _QQQ_LOCK:
        candidates = [store.get(symbol) for store in
                      (_TOP20_QUOTES, _INDUSTRY_QUOTES, _ETF_QUOTES, _MARKET_WIDGET_QUOTES)]
        if symbol == "QQQ":
            candidates.append(_QQQ_QUOTE)
        # A current-session trade remains the quote even when the symbol has
        # not traded again for hours. Do not expire it by the wall clock.
        if any(q and q.get("reference_close_session") == session_key
               and type(q.get("price")) in (int, float)
               and math.isfinite(q["price"]) and 0 < q["price"] < 10000000
               and type(q.get("received_at_ms")) is int
               and 0 < q["received_at_ms"] <= now_ms + 5000
               for q in candidates):
            return None
    with _US_CLOSE_LOCK:
        if not _US_CLOSE_CACHE.get("day") or time.monotonic() - _US_CLOSE_LAST_READ >= 3:
            _us_close_merge(_us_close_read_disk())
            _US_CLOSE_LAST_READ = time.monotonic()
        row = _US_CLOSE_CACHE["items"].get(symbol)
        stored = dict(row) if isinstance(row, dict) else None
        record_day = (stored or {}).get("record_day", _US_CLOSE_CACHE.get("day"))
    if stored:
        try:
            record_date = datetime.strptime(record_day, "%Y-%m-%d").date()
            today = datetime.strptime(day, "%Y-%m-%d").date()
            observed = datetime.fromtimestamp(stored["observed_at_ms"] / 1000, _US_CLOSE_NY)
            observed_phase, observed_session_day = _us_close_phase(observed.astimezone(timezone.utc))
            price = stored["price"]
            change_pct = stored.get("change_pct")
            reference_date = stored.get("reference_close_date")
            if (today != record_date or observed_phase == "none"
                    or observed_session_day != record_day
                    or type(price) not in (int, float) or not math.isfinite(price)
                    or not 0 < price < 10000000
                    or (change_pct is not None and (
                        type(change_pct) not in (int, float) or not math.isfinite(change_pct)
                        or not -100 < change_pct < 10000 or reference_date != session_key
                    ))
                    or (change_pct is None and reference_date not in (None, session_key))):
                stored = None
        except (KeyError, TypeError, ValueError, OverflowError):
            stored = None
    if stored:
        price = float(stored["price"])
        change_pct = stored.get("change_pct") if stored.get("change_basis") == "regular_close" else None
        reference_date = stored.get("reference_close_date") if change_pct is not None else None
        if change_pct is None:
            percent, close_date = validated_change(
                symbol, stored.get("exchange") or exchange or _CLOSE_EXCHANGES.get(symbol),
                price, now=now
            )
            if type(percent) in (int, float) and math.isfinite(percent):
                change_pct, reference_date = percent, close_date
                _us_close_remember({
                    "symbol": symbol, "exchange": stored.get("exchange") or exchange,
                    "price": price, "change_pct": percent,
                    "reference_close_date": close_date,
                    "reference_close_session": session_key,
                    "received_at_ms": int(stored["observed_at_ms"]),
                }, now=now)
        return {
            "symbol": symbol, "exchange": stored.get("exchange") or exchange,
            "price": price, "change_pct": change_pct,
            "reference_close_date": reference_date,
            "reference_close_session": session_key,
            "received_at_ms": int(stored["observed_at_ms"]),
            "stale": False,
            "source": "kiwoom:last-verified" if stored.get("extended") else "kiwoom:regular-last-verified",
            "market_session": "last_verified_tick" if stored.get("extended") else "last_regular_tick",
        }
    return _last_session_close(symbol, exchange, now=now, wait=0)




def _origin_allowed(origin):
    if origin in ALLOWED_ORIGINS:
        return True
    try:
        parsed = urlsplit(origin)
        host = (parsed.hostname or "").lower()
        return (parsed.scheme == "https" and
                (host == "gaemigtp-main.pages.dev" or
                 host.endswith(".gaemigtp-main.pages.dev")))
    except (TypeError, ValueError):
        return False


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
        if (held and quote.get("change_pct") is None
                and held.get("change_pct") is not None
                and held.get("reference_close_date") == session):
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
        if held and held.get("symbol") == symbol:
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
            from backend.us_quote_change import _target
            quote = {
                "symbol": "QQQ",
                "price": float(price),
                "change_pct": float(change) if change is not None else None,
                "reference_close_date": close_date,
                "reference_close_session": _target(datetime.now(timezone.utc))[0].isoformat(),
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
            if not quote.get("stale")
            and quote.get("reference_close_session") == reference_session
            and type(quote.get("price")) in (int, float)
            and math.isfinite(quote["price"]) and quote["price"] > 0
            and type(quote.get("received_at_ms")) is int
            and quote["received_at_ms"] <= now_ms + 5000}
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
                        "reference_close_session": reference_session,
                        "received_at_ms": int(time.time() * 1000), "stale": False,
                        "source": "kiwoom:rest",
                        "kiwoom_change_pct": result.get("change_pct"),
                    }
                _MARKET_WIDGET_REST_CACHE[symbol] = (refresh_at, quote)
            if quote and quote.get("reference_close_session") == reference_session and quote.get("change_pct") is None:
                change, close_date = _validated_snapshot_change(
                    symbol, MARKET_WIDGET_ETF_EXCHANGES[symbol], quote["price"],
                    snapshot_at=datetime.fromtimestamp(quote["received_at_ms"] / 1000, timezone.utc))
                if change is not None:
                    quote.update(change_pct=change, reference_close_date=close_date)
            if quote and quote.get("reference_close_session") == reference_session:
                _us_close_remember(quote)
            held = _us_close_get(symbol, exchange=MARKET_WIDGET_ETF_EXCHANGES[symbol])
            # Keep the newest quote from this session; no-trade time is not expiry.
            if (quote and quote.get("reference_close_session") == reference_session
                    and (not held or quote["received_at_ms"] >= held["received_at_ms"])):
                live[symbol] = dict(quote)
            elif held:
                live[symbol] = held
    return [_display_kiwoom_rate(live[symbol]) for symbol in sorted(live)]


def _qqq_snapshot():
    held = _us_close_get("QQQ", exchange="ND")
    if held or _us_close_phase()[0] == "none":
        return held
    now_ms = int(time.time() * 1000)
    with _QQQ_LOCK:
        live = dict(_QQQ_QUOTE) if _QQQ_QUOTE else None
    from backend.us_quote_change import _target
    session_key = _target(datetime.now(timezone.utc))[0].isoformat()
    if (live is not None and live.get("reference_close_session") == session_key
            and type(live.get("price")) in (int, float) and live["price"] > 0):
        live["stale"] = False
        return _display_kiwoom_rate(live)

    fallback = _get_qqq_rest_snapshot()
    candidates = [quote for quote in (live, fallback) if quote is not None]
    if not candidates:
        return None
    quote = max(candidates, key=lambda item: item["received_at_ms"])
    quote["stale"] = quote.get("reference_close_session") != session_key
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


def _warm_industry_quotes_once():
    # Existing visible stock/ETF live fallbacks stay intact. The fixed
    # center's metadata is now loaded by viewers or membership refresh only.
    _refresh_targeted_live_quotes()
    _get_us_industry_etf_quotes(background=True)


def _start_industry_warmer():
    """Keep only currently used stock and ETF quote fallbacks warm."""
    def runner():
        while True:
            try:
                _warm_industry_quotes_once()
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
                     and type(quote.get("price")) in (int, float)
                     and math.isfinite(quote["price"]) and quote["price"] > 0
                     and type(quote.get("received_at_ms")) is int
                     and quote["received_at_ms"] <= int(now.timestamp() * 1000) + 5000}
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
            from backend.kis_broadcast_sector_etfs import snapshot as proxy_snapshot, header_snapshot
            return self._json(200, {"ok": True, "items": _get_us_industry_etf_quotes(),
                                    "proxy_items": proxy_snapshot(),
                                    "sector_etf_header": header_snapshot()})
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
        # Additive domestic selector on the already allowlisted read-only route.
        # All legacy and heatmap US requests follow the original path unchanged.
        if path.path == "/market/us-industries" and parse_qs(path.query).get("view") == ["kr-etf-ranks"]:
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "items": []})
            try:
                from backend.providers.broadcast_etf_ranks import kr_snapshot
                from backend.providers.kiwoom_kr_sectors import center_snapshot, center_stocks_snapshot, center_indices_snapshot
                part=parse_qs(path.query).get("part",["combined"])
                if part == ["rank"]:
                    ranks=kr_snapshot()
                    return self._json(200 if ranks.get("ok") else 503,ranks)
                if part == ["stocks"]:
                    stocks=center_stocks_snapshot()
                    result={k:v for k,v in stocks.items() if k!="benchmarks"}
                    return self._json(200,{"ok":True,"market":"kr","source":"kis:intstock-multprice:UN",**result})
                if part == ["indices"]:
                    return self._json(200,{"ok":True,"market":"kr",**center_indices_snapshot()})
                if part != ["combined"]:
                    return self._json(400,{"ok":False,"error":"invalid_kr_quote_part"})
                ranks=kr_snapshot()
                if not ranks.get("ok"):return self._json(503,ranks)
                result={**ranks,**center_snapshot()}
            except Exception:
                return self._json(503,{"ok":False,"error":"kr_etf_rank_unavailable","items":[]})
            return self._json(200,result)
        if path.path == "/market/us-industries" and parse_qs(path.query).get("view") == ["kr-strong"]:
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "items": []})
            try:
                from backend.providers.kiwoom_kr_sectors import snapshot
                result = snapshot()
            except Exception:
                return self._json(503, {"ok": False, "error": "kr_sector_unavailable", "items": []})
            return self._json(200 if result.get("ok") else 503, result)
        if path.path == "/market/us-industries" and parse_qs(path.query).get("view") == ["us-etf-ranks"]:
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "error": "industry_api_unavailable"})
            try:
                from backend.providers.broadcast_us_etf_ranks import us_snapshot
                result=us_snapshot()
            except Exception:
                return self._json(503,{"ok":False,"error":"us_etf_rank_unavailable","items":[]})
            return self._json(200 if result.get("ok") else 503,result)
        if path.path == "/market/us-industries" and parse_qs(path.query).get("view") == ["us-official-ranks"]:
            if not getattr(self.server, "qqq_feed_enabled", False):
                return self._json(503, {"ok": False, "error": "industry_api_unavailable"})
            result = _get_us_official_ranks()
            return self._json(200 if result.get("ok") else 503, result)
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
            # Retired night-futures widget: no KIS night feed or polling.
            from backend.kis_broadcast_sector_etfs import start as start_sector_etfs
            start_sector_etfs()
        server.serve_forever()


if __name__ == "__main__":
    # The systemd entry point uses -m. Baseline helpers must read the running
    # process's Kiwoom capture cache, including the final unsaved trade.
    import sys
    sys.modules["backend.kiwoom_us_top20_api"] = sys.modules[__name__]
    main()
