#!/usr/bin/env python3
"""Read-only: count unusual US option trades on 2026-12-17 for that day's trading-value Top 20.
GET requests to Alpaca only (no orders, no service changes). Key values are never printed.
Universe: symbols in the server's Kiwoom TOP100/TOP20 files. Yesterday's Top 20 is re-ranked
from Alpaca SIP daily bars (volume x VWAP); the TOP20 file is printed for comparison.
Option volume = contract dailyBar dated 2026-12-17 (indicative feed); open interest = contracts API."""
import datetime as dt, json, os, time, urllib.error, urllib.parse, urllib.request

DAY = "2026-12-17"
def emit(k, v): print(k + "=" + json.dumps(v, ensure_ascii=False, default=str), flush=True)
def first(*n): return next((os.environ[x] for x in n if os.environ.get(x)), None)
key = first("APCA_API_KEY_ID", "ALPACA_API_KEY_ID", "ALPACA_API_KEY", "ALPACA_KEY_ID", "ALPACA_KEY")
sec = first("APCA_API_SECRET_KEY", "ALPACA_API_SECRET_KEY", "ALPACA_API_SECRET", "ALPACA_SECRET_KEY", "ALPACA_SECRET")
HDR = {"APCA-API-KEY-ID": key or "", "APCA-API-SECRET-KEY": sec or "", "Accept": "application/json"}
CALLS = {"n": 0}

def get(url):
    time.sleep(0.35)
    CALLS["n"] += 1
    req = urllib.request.Request(url, headers=HDR)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return 200, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(min(int(e.headers.get("retry-after") or 10), 30)); continue
            return e.code, {"error_body": e.read().decode(errors="replace")[:200]}
        except Exception as e:
            if attempt < 2: time.sleep(3); continue
            return None, {"error": type(e).__name__}

emit("HAS_KEY", bool(key and sec))
emit("NOW_UTC", dt.datetime.now(dt.timezone.utc).isoformat())
if not (key and sec): raise SystemExit(0)

def load(path):
    try:
        with open(path, encoding="utf-8") as h: return json.load(h)
    except Exception as e: return {"error": type(e).__name__}
t20 = load("/var/lib/gaemigtp-news/kiwoom-us-top20-news.json")
t100 = load("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json")
emit("TOP20_FILE", {"captured_at": t20.get("captured_at"), "items": [
    [i.get("rank"), i.get("symbol"), i.get("trading_value"), i.get("volume")] for i in (t20.get("items") or [])]})
emit("TOP100_FILE", {"captured_at": t100.get("captured_at"), "count": len(t100.get("items") or [])})
universe = []
for i in (t100.get("items") or []) + (t20.get("items") or []):
    s = i.get("symbol")
    if s and s not in universe: universe.append(s)

# Re-rank 2026-12-17 trading value from Alpaca SIP daily bars (dollar volume = v * vw).
dv, page = {}, None
while universe:
    q = {"symbols": ",".join(universe), "timeframe": "1Day", "start": DAY, "end": DAY,
         "feed": "sip", "adjustment": "raw", "limit": 10000}
    if page: q["page_token"] = page
    st, d = get("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q))
    if st != 200: emit("STOCK_BARS_ERROR", {"status": st, **d}); break
    for s, bars in (d.get("bars") or {}).items():
        for b in bars:
            if str(b.get("t", "")).startswith(DAY): dv[s] = b["v"] * b["vw"]
    page = d.get("next_page_token")
    if not page: break
ranked = sorted(dv, key=dv.get, reverse=True)[:20]
if len(ranked) == 20:
    top, basis = ranked, "alpaca_sip_dollar_volume_within_server_top100_universe"
else:
    top, basis = [i["symbol"] for i in (t20.get("items") or [])][:20], "kiwoom_top20_file"
emit("TOP20_USED", {"basis": basis, "symbols": [[s, round(dv.get(s, 0) / 1e9, 2)] for s in top]})

C = {"c1_vol_ge_oi_1000": 0, "c2_vol_ge_3x_oi_1000": 0, "c3_vol_ge_5x_oi_5000": 0, "oi_zero_vol_ge_1000": 0}
C_ex = dict(C)  # same, excluding contracts expiring 2026-12-18 (1 day left)
hits, per_sym, oi_dates, bar_dates_other = [], {}, {}, 0
for sym in top:
    # open interest from the contracts API (paper host works for this key)
    oi, page = {}, None
    while True:
        q = {"underlying_symbols": sym, "limit": 10000, "expiration_date_gte": "2026-12-18",
             "expiration_date_lte": "2030-12-31"}
        if page: q["page_token"] = page
        st, d = get("https://paper-api.alpaca.markets/v2/options/contracts?" + urllib.parse.urlencode(q))
        if st != 200: emit("CONTRACTS_ERROR", {"symbol": sym, "status": st, **d}); break
        for c in d.get("option_contracts") or []:
            oi[c["symbol"]] = (float(c["open_interest"]) if c.get("open_interest") not in (None, "") else None)
            od = c.get("open_interest_date"); oi_dates[od] = oi_dates.get(od, 0) + 1
        page = d.get("next_page_token")
        if not page: break
    cv = pv = 0; n = 0; page = None
    while True:
        q = {"feed": "indicative", "limit": 1000, "expiration_date_gte": "2026-12-18"}
        if page: q["page_token"] = page
        st, d = get("https://data.alpaca.markets/v1beta1/options/snapshots/" + urllib.parse.quote(sym) + "?" + urllib.parse.urlencode(q))
        if st != 200: emit("CHAIN_ERROR", {"symbol": sym, "status": st, **d}); break
        for osym, s in (d.get("snapshots") or {}).items():
            n += 1
            b = s.get("dailyBar") or {}
            if not str(b.get("t", "")).startswith(DAY):
                if b: bar_dates_other += 1
                continue
            v = b.get("v") or 0
            right = osym[-9]; exp = "20" + osym[-15:-9]
            exp = exp[:4] + "-" + exp[4:6] + "-" + exp[6:8]
            if right == "C": cv += v
            else: pv += v
            o = oi.get(osym)
            near = exp == "2026-12-18"
            flags = []
            if o is not None and o > 0:
                if v >= o and v >= 1000: flags.append("c1_vol_ge_oi_1000")
                if v >= 3 * o and v >= 1000: flags.append("c2_vol_ge_3x_oi_1000")
                if v >= 5 * o and v >= 5000: flags.append("c3_vol_ge_5x_oi_5000")
            elif o == 0 and v >= 1000: flags.append("oi_zero_vol_ge_1000")
            for f in flags:
                C[f] += 1
                if not near: C_ex[f] += 1
            if "c2_vol_ge_3x_oi_1000" in flags or "oi_zero_vol_ge_1000" in flags:
                hits.append({"sym": sym, "contract": osym, "exp": exp, "right": right,
                             "strike": int(osym[-8:]) / 1000, "vol": v, "oi": o,
                             "premium_musd": round(v * (b.get("vw") or 0) * 100 / 1e6, 2),
                             "close": b.get("c"), "iv": s.get("impliedVolatility")})
        page = d.get("next_page_token")
        if not page: break
    per_sym[sym] = {"contracts": n, "call_vol": cv, "put_vol": pv,
                    "pc_ratio": round(pv / cv, 2) if cv else None}
emit("PER_SYMBOL", per_sym)
emit("OI_DATES", oi_dates)
emit("BARS_NOT_FROM_DAY", bar_dates_other)
emit("COUNTS_ALL", C)
emit("COUNTS_EXCL_EXP_1218", C_ex)
ex = [h for h in hits if h["exp"] != "2026-12-18"]
emit("HITS_BY_SYMBOL", {s: sum(1 for h in ex if h["sym"] == s) for s in top})
for h in sorted(ex, key=lambda h: h["premium_musd"], reverse=True)[:12]: emit("TOP_HIT", h)
emit("API_CALLS", CALLS["n"])
