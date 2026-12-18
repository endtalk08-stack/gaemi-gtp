#!/usr/bin/env python3
"""Read-only: can the existing Alpaca key read US option data for free?
GETs only (no orders). Key values are never printed.
1) Option chain snapshot for NVDA on the free indicative feed (one page).
2) Option contracts list (open interest) on the trading API, live then paper host."""
import datetime as dt, json, os, urllib.error, urllib.parse, urllib.request

def emit(k, v): print(k + "=" + json.dumps(v, ensure_ascii=False, default=str), flush=True)
def first(*names): return next((os.environ[n] for n in names if os.environ.get(n)), None)

key = first("APCA_API_KEY_ID", "ALPACA_API_KEY_ID", "ALPACA_API_KEY", "ALPACA_KEY_ID", "ALPACA_KEY")
secret = first("APCA_API_SECRET_KEY", "ALPACA_API_SECRET_KEY", "ALPACA_API_SECRET", "ALPACA_SECRET_KEY", "ALPACA_SECRET")
emit("HAS_KEY", bool(key and secret))
HDR = {"APCA-API-KEY-ID": key or "", "APCA-API-SECRET-KEY": secret or "", "Accept": "application/json"}
RL = ("x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset")

def get(url):
    req = urllib.request.Request(url, headers=HDR)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, {h: r.headers.get(h) for h in RL}, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:300]
        return e.code, {h: e.headers.get(h) for h in RL}, {"error_body": body}
    except Exception as e:
        return None, {}, {"error": type(e).__name__}

now = dt.datetime.now(dt.timezone.utc)
emit("NOW_UTC", now.isoformat())
if not (key and secret):
    raise SystemExit(0)

today = now.date()
q = {"feed": "indicative", "limit": 1000,
     "expiration_date_gte": (today + dt.timedelta(days=1)).isoformat(),
     "expiration_date_lte": (today + dt.timedelta(days=10)).isoformat()}
status, rl, data = get("https://data.alpaca.markets/v1beta1/options/snapshots/NVDA?" + urllib.parse.urlencode(q))
emit("CHAIN_STATUS", {"status": status, "ratelimit": rl})
snaps = (data or {}).get("snapshots") or {}
if status == 200:
    emit("CHAIN_COUNT", {"contracts": len(snaps), "has_next_page": bool(data.get("next_page_token"))})
    fields = {}
    call_vol = put_vol = with_vol = with_iv = with_greeks = 0
    latest_trade = None
    for sym, s in snaps.items():
        for f in s: fields[f] = fields.get(f, 0) + 1
        is_call = sym[-9] == "C"
        v = ((s.get("dailyBar") or {}).get("v")) or 0
        if v: with_vol += 1
        if is_call: call_vol += v
        else: put_vol += v
        if s.get("impliedVolatility") is not None: with_iv += 1
        if s.get("greeks"): with_greeks += 1
        t = (s.get("latestTrade") or {}).get("t")
        if t and (latest_trade is None or t > latest_trade): latest_trade = t
    emit("CHAIN_FIELDS_PRESENT", fields)
    emit("CHAIN_SUMMARY", {"with_volume": with_vol, "with_iv": with_iv, "with_greeks": with_greeks,
         "call_volume": call_vol, "put_volume": put_vol,
         "put_call_volume_ratio": round(put_vol / call_vol, 3) if call_vol else None,
         "newest_trade_time": latest_trade})
    top = sorted(snaps.items(), key=lambda kv: ((kv[1].get("dailyBar") or {}).get("v") or 0), reverse=True)[:3]
    for sym, s in top:
        emit("SAMPLE", {"symbol": sym, "dailyBar": s.get("dailyBar"), "impliedVolatility": s.get("impliedVolatility"),
             "greeks": s.get("greeks"), "latestTrade": s.get("latestTrade"), "latestQuote": s.get("latestQuote")})
else:
    emit("CHAIN_ERROR", data)

cq = urllib.parse.urlencode({"underlying_symbols": "NVDA", "limit": 5,
     "expiration_date_gte": q["expiration_date_gte"], "expiration_date_lte": q["expiration_date_lte"]})
for host in ("https://api.alpaca.markets", "https://paper-api.alpaca.markets"):
    status, rl, data = get(host + "/v2/options/contracts?" + cq)
    rows = (data or {}).get("option_contracts") or []
    emit("CONTRACTS", {"host": host, "status": status, "count": len(rows),
         "sample": [{k: r.get(k) for k in ("symbol", "type", "strike_price", "expiration_date",
                     "open_interest", "open_interest_date", "close_price", "close_price_date")} for r in rows[:3]],
         "error": data.get("error_body") if isinstance(data, dict) else None})
    if status == 200: break
