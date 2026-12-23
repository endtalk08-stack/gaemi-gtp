"""Read Kiwoom US trade ticks and the existing local TOP20 membership."""
import asyncio
import datetime as dt
import json
import math
import re
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "wss://api.kiwoom.com:10000/api/us/websocket"
EXCHANGES = {"ND", "NY", "NA"}
MARKET_WIDGET_ETF_EXCHANGES = {"SPY": "NY", "DIA": "NY"}
LOCAL_TOP20_PATH = "/var/lib/gaemigtp-news/kiwoom-us-top20-news.json"

def _open_us_session():
    now = dt.datetime.now(ZoneInfo("America/New_York"))
    # Include the overnight/day market as well as premarket, regular and after.
    # US trading week: Sunday 20:00 ET through Friday 20:00 ET.
    return (now.weekday() < 4 or
            (now.weekday() == 4 and now.time() < dt.time(20, 0)) or
            (now.weekday() == 6 and now.time() >= dt.time(20, 0)))

def _num(value):
    try:
        if isinstance(value, bool) or value is None:
            return None
        n = float(str(value).strip().replace(",", ""))
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None

def _parse_price_event(message, selected, *, reference_fields=None):
    """Whitelist accepted FE fields and exact registered ticker/exchange."""
    if not isinstance(message, dict) or message.get("trnm") != "REAL":
        return {}
    updates = {}
    for item in (message.get("data") if isinstance(message.get("data"), list) else []):
        if not isinstance(item, dict) or item.get("type") != "FE":
            continue
        raw = str(item.get("item") or "").strip().upper()
        symbol = raw if raw in selected else ""
        if not symbol:
            for candidate, exchange in selected.items():
                if raw == candidate + "." + exchange or raw == exchange + ":" + candidate:
                    symbol = candidate
                    break
        # Kiwoom's ranking uses BRKB; class-B share aliases must resolve
        # only to the registered NYSE BRKB, never to class A or another venue.
        if not symbol and selected.get("BRKB") == "NY":
            for alias in ("BRK.B", "BRK-B"):
                if raw in (alias, alias + ".NY", "NY:" + alias):
                    symbol = "BRKB"
                    break
        if not symbol:
            continue
        fields = item.get("values")
        if not isinstance(fields, dict):
            continue
        price = _num(fields.get("10"))
        pct = _num(fields.get("12"))
        if price is None or not 0 < abs(price) < 10000000:
            continue
        if pct is not None and not -100 < pct < 100000:
            pct = None
        # Official Kiwoom FE fields: 17=session high, 18=session low.
        # The sidebar and central metrics must share this exact FE update.
        high = _num(fields.get("17"))
        low = _num(fields.get("18"))
        high = abs(high) if high is not None and 0 < abs(high) < 10000000 else None
        low = abs(low) if low is not None and 0 < abs(low) < 10000000 else None
        if high is not None and low is not None and high < low:
            high, low = None, None
        updates[symbol] = (abs(price), pct, high, low)
        if reference_fields is not None:
            reference_fields[symbol] = {key: fields.get(key) for key in ("290", "50001", "50900", "50901", "50902", "50903")}
    return updates

def _ranked_symbols(snapshot_path=None):
    """Read one complete Kiwoom Top-20 snapshot from DigitalOcean local storage."""
    path = Path(snapshot_path or LOCAL_TOP20_PATH)
    if path.is_symlink():
        raise ValueError("unsafe_local_ranking_path")
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schema_version") != 1
            or data.get("source") != "kiwoom" or data.get("market") != "US"
            or data.get("rank_type") != "trading_value"):
        raise ValueError("invalid_local_kiwoom_snapshot")
    rows = data.get("items")
    if not isinstance(rows, list) or len(rows) != 20:
        raise ValueError("incomplete_local_kiwoom_top20")
    selected, ranks = {}, set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid_local_kiwoom_row")
        rank = row.get("rank")
        symbol = row.get("symbol")
        exchange = row.get("exchange")
        if (type(rank) is not int or not 1 <= rank <= 20 or rank in ranks
                or not isinstance(symbol, str)
                or not re.fullmatch(r"[A-Z0-9.\-]{1,20}", symbol)
                or symbol in selected or exchange not in EXCHANGES):
            raise ValueError("invalid_local_kiwoom_row")
        ranks.add(rank)
        selected[symbol] = exchange
    if ranks != set(range(1, 21)):
        raise ValueError("incomplete_local_kiwoom_top20")
    return data.get("captured_at"), selected


def _industry_only_symbols(industry, ranked):
    """Keep shared QQQ/TOP20 symbols in their existing FE subscription groups."""
    return {symbol: exchange for symbol, exchange in industry.items()
             if symbol != "QQQ" and symbol not in ranked}

def _kiwoom_fe_symbol(symbol, exchange):
    """Translate the app's canonical ticker to Kiwoom's case-sensitive FE code."""
    if symbol == "BRKB" and exchange == "NY":
        return "BRKb"
    return symbol


async def _register_fe(ws, group, symbols, *, refresh, on_tick=None):
    await ws.send(json.dumps({
        "trnm": "REG", "grp_no": group, "refresh": refresh,
        "data": [{"item": [{"jmcode": _kiwoom_fe_symbol(symbol, exchange), "stex_tp": exchange}
                          for symbol, exchange in symbols.items()], "type": ["FE"]}],
    }))
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 10
    while (remaining := deadline - loop.time()) > 0:
        try:
            frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=remaining))
        except asyncio.TimeoutError:
            return False
        if not isinstance(frame, dict):
            continue
        trnm = str(frame.get("trnm", "")).upper()
        if trnm == "PING":
            await ws.send(json.dumps(frame))
        elif trnm == "REG":
            return str(frame.get("return_code", "")) in ("0", "0000")
        elif on_tick is not None:
            on_tick(frame)
    return False


async def run_qqq_fe_stream(
    on_quote, *, on_top20=None, on_industry=None, on_etf=None,
    get_industry_symbols=None, get_etf_symbols=None,
):
    """One Kiwoom socket with independent groups for stocks and ETFs."""
    from backend.providers.kiwoom_us_quotes import issue_access_token

    try:
        from websockets.asyncio.client import connect
    except ImportError:
        from websockets.client import connect

    qqq = {"QQQ": "ND"}
    loop = asyncio.get_running_loop()
    pending_industry_refresh = None
    pending_etf_refresh = None
    retry_delay = 5
    widget_registration_retry_at = 0.0
    while True:
        if not _open_us_session():
            await asyncio.sleep(60)
            continue
        try:
            token = issue_access_token()
            async with connect(
                URL, open_timeout=8, close_timeout=2,
                ping_interval=None, max_size=131072,
            ) as ws:
                await ws.send(json.dumps({"trnm": "LOGIN", "token": token}))
                login_ok = False
                for _ in range(5):
                    try:
                        frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=7))
                    except asyncio.TimeoutError:
                        continue
                    if not isinstance(frame, dict):
                        continue
                    trnm = str(frame.get("trnm", "")).upper()
                    if trnm == "PING":
                        await ws.send(json.dumps(frame))
                    elif trnm == "LOGIN":
                        login_ok = str(frame.get("return_code", "")) in ("0", "0000")
                        break
                if not login_ok:
                    raise RuntimeError("kiwoom_qqq_login_not_confirmed")
                group1_symbols = dict(qqq)
                with_market_widgets = loop.time() >= widget_registration_retry_at
                if with_market_widgets:
                    group1_symbols.update(MARKET_WIDGET_ETF_EXCHANGES)
                    widget_registration_retry_at = loop.time() + 120
                if not await _register_fe(ws, "1", group1_symbols, refresh="1"):
                    if with_market_widgets:
                        # Reconnect before retrying QQQ so a late REG reply
                        # cannot be mistaken for the reply to the next request.
                        print("KIWOOM_MARKET_WIDGET_FE_REGISTRATION_FAILED", flush=True)
                        continue
                    raise RuntimeError("kiwoom_qqq_registration_not_confirmed")
                if with_market_widgets:
                    widget_registration_retry_at = 0.0

                print("KIWOOM_QQQ_FE_CONNECTED", flush=True)
                retry_delay = 5
                ranked = {}
                industry_ranked = {}
                industry_registered = {}
                etf_ranked = {}
                etf_registered = {}
                selected = group1_symbols
                next_ranking_check = 0.0
                next_industry_check = 0.0
                next_etf_check = 0.0
                seen_symbols = set()
                # Read-only diagnostics on the EXISTING Kiwoom connection.
                # Never log token, raw trade values, or full response payloads.
                _diag = {"frames": 0, "real": 0, "items": 0, "fe": 0, "parsed": 0}
                _reference_diag = {}
                _diag_next = loop.time() + 60
                # Diagnostic counters only: observe existing frames, never subscribe again.
                _brk_trace = {"raw": {}, "price_valid": 0, "parsed": 0, "forwarded": 0,
                              "controls_raw": {}, "other_raw_symbols": []}

                def publish(frame):
                    from backend.us_quote_change import observe_kiwoom_fe_reference, validated_change
                    if isinstance(frame, dict):
                        _diag["frames"] += 1
                        if str(frame.get("trnm", "")).upper() == "REAL":
                            _diag["real"] += 1
                            data = frame.get("data")
                            if isinstance(data, list):
                                _diag["items"] += len(data)
                                _diag["fe"] += sum(1 for item in data if isinstance(item, dict) and item.get("type") == "FE")
                                for item in data:
                                    if not isinstance(item, dict) or item.get("type") != "FE":
                                        continue
                                    raw = str(item.get("item") or "").strip().upper()
                                    if not re.fullmatch(r"[A-Z0-9.: /_-]{1,32}", raw):
                                        continue
                                    compact = re.sub(r"[^A-Z0-9]", "", raw)
                                    if "BRK" in compact or "BERKSHIRE" in compact:
                                        counts = _brk_trace["raw"]
                                        if raw in counts or len(counts) < 24:
                                            counts[raw] = counts.get(raw, 0) + 1
                                        fields = item.get("values")
                                        price = _num(fields.get("10")) if isinstance(fields, dict) else None
                                        if price is not None and 0 < abs(price) < 10000000:
                                            _brk_trace["price_valid"] += 1
                                    elif raw in ("F", "JPM", "BAC", "INSM"):
                                        controls = _brk_trace["controls_raw"]
                                        controls[raw] = controls.get(raw, 0) + 1
                                    elif raw not in selected:
                                        others = _brk_trace["other_raw_symbols"]
                                        if len(others) < 100 and raw not in others:
                                            others.append(raw)
                            if _diag["real"] <= 3:
                                sample = next((item for item in data if isinstance(item, dict)), {}) if isinstance(data, list) else {}
                                values = sample.get("values")
                                print("KIWOOM_FE_FRAME_SHAPE=" + json.dumps({
                                    "trnm": str(frame.get("trnm", ""))[:20],
                                    "data_type": type(data).__name__,
                                    "type": str(sample.get("type", ""))[:12],
                                    "item_format": str(sample.get("item", ""))[:32],
                                    "keys": sorted(str(k)[:8] for k in values)[:30] if isinstance(values, dict) else [],
                                }, separators=(",", ":")), flush=True)
                    reference_fields = {}
                    parsed = _parse_price_event(frame, selected, reference_fields=reference_fields)
                    _diag["parsed"] += len(parsed)
                    if "BRKB" in parsed:
                        _brk_trace["parsed"] += 1
                    for symbol, (price, change_pct, high, low) in parsed.items():
                        now = dt.datetime.now(dt.timezone.utc)
                        status = observe_kiwoom_fe_reference(symbol, selected[symbol], price,
                                                            reference_fields[symbol], now=now)
                        _reference_diag[status] = _reference_diag.get(status, 0) + 1
                        verified_pct, close_date = validated_change(symbol, selected[symbol], price, now=now)
                        on_quote({"symbol": symbol, "exchange": selected[symbol], "price": price, "change_pct": verified_pct,
                                  "reference_close_date": close_date,
                                  "kiwoom_change_pct": change_pct,
                                  "high": high, "low": low})
                        if symbol == "BRKB":
                            _brk_trace["forwarded"] += 1
                        if symbol not in seen_symbols:
                            if symbol == "BRKB":
                                print("KIWOOM_BRKB_FIRST_FE_TICK", flush=True)
                            seen_symbols.add(symbol)
                            if len(seen_symbols) in (1, 2, 10, 20, 40, 60):
                                print("KIWOOM_FE_DISTINCT_TICKS=" + str(len(seen_symbols)), flush=True)

                while _open_us_session():
                    if on_top20 is not None and loop.time() >= next_ranking_check:
                        next_ranking_check = loop.time() + 30
                        try:
                            _, wanted = _ranked_symbols()
                        except (OSError, ValueError):
                            wanted = ranked
                        if wanted != ranked:
                            # Group 2 is only the trading-value stock ranking.
                            top20 = {symbol: exchange for symbol, exchange in wanted.items() if symbol != "QQQ"}
                            early_frames = []
                            if await _register_fe(ws, "2", top20, refresh="0", on_tick=early_frames.append):
                                ranked = wanted
                                selected = {**top20, **industry_ranked, **etf_ranked, **group1_symbols}
                                on_top20(dict(wanted))
                                for early in early_frames:
                                    publish(early)
                                next_industry_check = 0.0
                                print("KIWOOM_TOP20_FE_REGISTERED=" + str(len(wanted)), flush=True)
                            else:
                                print("KIWOOM_TOP20_FE_REGISTRATION_FAILED", flush=True)
                                next_ranking_check = loop.time() + 120

                    # Group 3 includes one backfill candidate for the software/biotech map deduplication.
                    # The 30-minute check refreshes membership, never quote values.
                    if (get_industry_symbols is not None
                            and pending_industry_refresh is None
                            and loop.time() >= next_industry_check):
                        pending_industry_refresh = loop.run_in_executor(None, get_industry_symbols)

                    if pending_industry_refresh is not None and pending_industry_refresh.done():
                        refresh = pending_industry_refresh
                        pending_industry_refresh = None
                        next_industry_check = loop.time() + 1800
                        try:
                            raw_industry = refresh.result()
                            if not isinstance(raw_industry, dict):
                                raise ValueError("invalid_industry_symbols")
                            wanted_industry = {
                                symbol: exchange
                                for symbol, exchange in raw_industry.items()
                                if isinstance(symbol, str)
                                and re.fullmatch(r"[A-Z0-9.-]{1,20}", symbol)
                                and exchange in EXCHANGES
                                and symbol not in MARKET_WIDGET_ETF_EXCHANGES
                            }
                            subscribed_industry = _industry_only_symbols(wanted_industry, ranked)
                            if wanted_industry and (wanted_industry != industry_ranked
                                                    or subscribed_industry != industry_registered):
                                early_frames = []
                                if await _register_fe(
                                    ws, "3", subscribed_industry,
                                    refresh="1" if not industry_registered else "0",
                                    on_tick=early_frames.append,
                                ):
                                    industry_ranked = wanted_industry
                                    industry_registered = subscribed_industry
                                    top20 = {
                                        symbol: exchange for symbol, exchange in ranked.items()
                                        if symbol != "QQQ"
                                    }
                                    selected = {**top20, **industry_ranked, **etf_ranked, **group1_symbols}
                                    if on_industry is not None:
                                        on_industry(dict(industry_ranked))
                                    for early in early_frames:
                                        publish(early)
                                    print("KIWOOM_INDUSTRY_STOCK_FE_REGISTERED=" + str(len(industry_registered)), flush=True)
                                    print("KIWOOM_BRKB_FE_MEMBERSHIP=" + json.dumps({
                                        "industry": wanted_industry.get("BRKB"),
                                        "group3": subscribed_industry.get("BRKB"),
                                        "top20": ranked.get("BRKB"),
                                    }, separators=(",", ":")), flush=True)
                                else:
                                    print("KIWOOM_INDUSTRY_STOCK_FE_REGISTRATION_FAILED", flush=True)
                                    next_industry_check = loop.time() + 120
                        except Exception as exc:
                            print("KIWOOM_INDUSTRY_STOCK_FE_REFRESH_FAILED=" + type(exc).__name__, flush=True)
                            next_industry_check = loop.time() + 120

                    # Group 4 is the independent ETF feed. Its ticker/exchange
                    # membership is fixed, so load it once per connection and
                    # retry only when registration fails.
                    if (get_etf_symbols is not None
                            and pending_etf_refresh is None
                            and loop.time() >= next_etf_check):
                        pending_etf_refresh = loop.run_in_executor(None, get_etf_symbols)

                    if pending_etf_refresh is not None and pending_etf_refresh.done():
                        refresh = pending_etf_refresh
                        pending_etf_refresh = None
                        try:
                            raw_etf = refresh.result()
                            if not isinstance(raw_etf, dict):
                                raise ValueError("invalid_etf_symbols")
                            wanted_etf = {
                                symbol: exchange
                                for symbol, exchange in raw_etf.items()
                                if isinstance(symbol, str)
                                and re.fullmatch(r"[A-Z0-9.-]{1,20}", symbol)
                                and exchange in EXCHANGES
                            }
                            if not wanted_etf:
                                raise ValueError("empty_etf_symbols")
                            if wanted_etf != etf_ranked or wanted_etf != etf_registered:
                                early_frames = []
                                if await _register_fe(
                                    ws, "4", wanted_etf,
                                    refresh="1" if not etf_registered else "0",
                                    on_tick=early_frames.append,
                                ):
                                    etf_ranked = wanted_etf
                                    etf_registered = wanted_etf
                                    top20 = {
                                        symbol: exchange for symbol, exchange in ranked.items()
                                        if symbol != "QQQ"
                                    }
                                    selected = {**top20, **industry_ranked, **etf_ranked, **group1_symbols}
                                    if on_etf is not None:
                                        on_etf(dict(etf_registered))
                                    for early in early_frames:
                                        publish(early)
                                    print("KIWOOM_ETF_FE_REGISTERED=" + str(len(etf_registered)), flush=True)
                                    next_etf_check = loop.time() + 86400
                                else:
                                    print("KIWOOM_ETF_FE_REGISTRATION_FAILED", flush=True)
                                    next_etf_check = loop.time() + 120
                            else:
                                next_etf_check = loop.time() + 86400
                        except Exception as exc:
                            print("KIWOOM_ETF_FE_REFRESH_FAILED=" + type(exc).__name__, flush=True)
                            next_etf_check = loop.time() + 120

                    try:
                        frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                    except asyncio.TimeoutError:
                        continue
                    if isinstance(frame, dict) and str(frame.get("trnm", "")).upper() == "PING":
                        await ws.send(json.dumps(frame))
                    else:
                        publish(frame)
                    if loop.time() >= _diag_next:
                        print("KIWOOM_FE_RX_COUNTS=" + json.dumps(_diag, separators=(",", ":"))
                              + " selected=" + str(len(selected)), flush=True)
                        print("KIWOOM_FE_REGULAR_REFERENCE=" + json.dumps(_reference_diag, separators=(",", ":")), flush=True)
                        _reference_diag.clear()
                        print("KIWOOM_BRKB_RAW_TRACE=" + json.dumps({
                            **_brk_trace, "selected": selected.get("BRKB"),
                            "group3": industry_registered.get("BRKB"),
                            "frames": _diag["real"],
                        }, separators=(",", ":")), flush=True)
                        _brk_trace = {"raw": {}, "price_valid": 0, "parsed": 0, "forwarded": 0,
                                      "controls_raw": {}, "other_raw_symbols": []}
                        _diag = {"frames": 0, "real": 0, "items": 0, "fe": 0, "parsed": 0}
                        _diag_next = loop.time() + 60
        except asyncio.CancelledError:
            for pending in (pending_industry_refresh, pending_etf_refresh):
                if pending is not None:
                    pending.cancel()
            await asyncio.gather(
                *(pending for pending in (pending_industry_refresh, pending_etf_refresh) if pending is not None),
                return_exceptions=True,
            )
            raise
        except Exception as exc:
            print("KIWOOM_QQQ_FE_RECONNECT=" + type(exc).__name__, flush=True)
            await asyncio.sleep(retry_delay)
            retry_delay = min(60, retry_delay * 2)
