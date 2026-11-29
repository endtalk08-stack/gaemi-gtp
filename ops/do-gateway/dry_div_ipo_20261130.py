"""Dry run (2 requests, no upload): 배당/IPO schedule rows and news for this month's window."""
import os, re, sys, types, datetime as dt
sys.path.insert(0, "/opt/gaemigtp-news/app")
for l in open("/var/lib/gaemigtp-news/tradingview.env"):
    m = re.match(r"^([A-Z0-9_]+)=(.*)$", l.strip())
    if m: os.environ[m.group(1)] = m.group(2).strip()
SRC = r'''
"""배당 and IPO for the 주요일정 widget and our own news (TradingView calendars, template text, no AI).

Every 6 hours (inside the econ-calendar job): one dividend-calendar request and one IPO-calendar
request (8 a day), both for this month's window like the earnings calendar.
* 배당: our US companies (backend/us_earnings_names.py) with an upcoming ex-dividend date. A row
  goes into the schedule on the ex-date; a news item is written when a newly announced dividend
  differs from the previous one ("록히드 마틴, 배당금 3.45달러→3.60달러로 4.3% 인상").
* IPO: every US listing in the window. A row goes into the schedule on the offer date; a news item
  is written once a priced listing is at most 2 days old.
The first run only remembers what it saw, so no backlog becomes news.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import urllib.parse
import urllib.request

DIVIDEND_API = "https://api.tradingviewapi.com/api/calendar/revenue"   # the API names it "revenue"
IPO_API = "https://api.tradingviewapi.com/api/calendar/ipo"
EVERY = dt.timedelta(hours=6)
IPO_NEWS_AGE = dt.timedelta(days=2)
KST = dt.timezone(dt.timedelta(hours=9))
EXCHANGES = {"NYSE": "뉴욕증권거래소", "NASDAQ": "나스닥", "AMEX": "아멕스", "NYSE ARCA": "NYSE 아카"}


def _get(url, params, api_key=None, opener=urllib.request.urlopen):
    api_key = (api_key or os.environ.get("TRADINGVIEW_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("tradingview_key_missing")
    request = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={
        "Authorization": "Bearer " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=40) as response:
        data = json.load(response)
    rows = (data.get("data") or {}).get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError("tradingview_bad_response")
    return rows


def _money(value):
    """0.53 -> '0.53', 3.6 -> '3.60', 1.93 -> '1.93' (dividends keep cents)."""
    return "%.2f" % value if value >= 0.1 else ("%.4f" % value).rstrip("0")


def _price(value):
    """16.0 -> '16', 15.5 -> '15.5' (IPO prices)."""
    return ("%.2f" % float(value)).rstrip("0").rstrip(".")


def _usd_big(value):
    """168888880 -> '1.7억 달러', 3284701542 -> '32.8억 달러'."""
    from backend.us_econ_calendar import ko_number
    return ko_number(value, None, "$")


def _day(ts):
    d = dt.datetime.fromtimestamp(ts, KST)
    return "%d월 %d일" % (d.month, d.day)


def _iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def build_dividends(rows, start, end):
    from backend.us_earnings_names import KO, name_for
    out, seen = [], set()
    for row in rows:
        symbol = str(row.get("symbol") or "")
        exchange, _, ticker = symbol.partition(":")
        ex, amount = row.get("dividend_ex_date_upcoming"), row.get("dividend_amount_upcoming")
        if (ticker not in KO or row.get("type") != "stock" or not isinstance(ex, (int, float))
                or not start <= ex <= end or not isinstance(amount, (int, float))):
            continue
        name = name_for(symbol, row.get("description"))
        if (name, ex) in seen:                       # GOOG and GOOGL
            continue
        seen.add((name, ex))
        prev = row.get("dividend_amount_recent")
        pay = row.get("dividend_payment_date_upcoming")
        out.append({"id": "dv:%s:%d" % (ticker, ex), "kind": "dividend", "title": name + " 배당", "time": _iso(ex),
                    "actual": _money(amount), "forecast": None,
                    "previous": _money(prev) if isinstance(prev, (int, float)) else None,
                    "ticker": ticker, "name": name, "amount": amount, "prev_amount": prev, "ex_ts": ex,
                    "pay_ts": pay if isinstance(pay, (int, float)) else None, "yield": row.get("dividends_yield")})
    return sorted(out, key=lambda i: i["time"])


def build_ipos(rows, start, end):
    out = []
    for row in rows:
        symbol = str(row.get("symbol") or "")
        exchange, _, ticker = symbol.partition(":")
        when = row.get("ipo_offer_time")
        if exchange not in EXCHANGES or not ticker or not isinstance(when, (int, float)) or not start <= when <= end:
            continue
        price = row.get("ipo_offer_price_usd")
        price_range = str(row.get("ipo_price_range_usd") or "").replace(" ", "")
        if "-" in price_range:
            try:
                price_range = "-".join(_price(x) for x in price_range.split("-", 1))
            except ValueError:
                pass
        name = " ".join(str(row.get("description") or ticker).split())[:50]
        out.append({"id": "ipo:%s:%d" % (ticker, when), "kind": "ipo", "title": "%s (%s)" % (name, ticker),
                    "time": _iso(when), "actual": _price(price) if isinstance(price, (int, float)) else None,
                    "forecast": price_range or None, "previous": None, "ticker": ticker, "name": name,
                    "exchange": exchange, "price": price, "price_range": price_range,
                    "deal": row.get("ipo_deal_amount_usd"), "mcap": row.get("ipo_market_cap_usd"), "ts": when})
    return sorted(out, key=lambda i: i["time"])


def dividend_news(item):
    prev, amount = item.get("prev_amount"), item["amount"]
    if not isinstance(prev, (int, float)) or prev <= 0 or abs(amount - prev) < 1e-6:
        return None
    up = amount > prev
    pct = ("%.1f" % (abs(amount - prev) / prev * 100)).rstrip("0").rstrip(".")
    word = "인상" if up else "인하"
    title = "%s, 배당금 %s달러→%s달러로 %s%% %s" % (item["name"], _money(prev), _money(amount), pct, word)
    body = "주당 배당금을 %s달러에서 %s달러로 %s%% %s. 배당락일은 %s" % (
        _money(prev), _money(amount), pct, "올렸어요" if up else "내렸어요", _day(item["ex_ts"]))
    body += (", 지급일은 %s이에요." % _day(item["pay_ts"])) if item.get("pay_ts") else "이에요."
    if isinstance(item.get("yield"), (int, float)) and item["yield"] > 0:
        body += " 배당수익률은 %s%%예요." % ("%.2f" % item["yield"]).rstrip("0").rstrip(".")
    return {"id": hashlib.sha1(("div:" + item["id"]).encode()).hexdigest()[:16], "source": "개미지티피",
            "category": "재무", "title": title, "summary": "%s %s (자료: TradingView)" % (item["name"], body), "url": "",
            "published_at": dt.datetime.now(dt.timezone.utc).isoformat(), "tickers": [item["ticker"]],
            "issues": ["#배당"], "markets": [], "keyword": "배당 " + word}


def ipo_news(item):
    if not isinstance(item.get("price"), (int, float)):
        return None
    where = EXCHANGES.get(item["exchange"], item["exchange"])
    title = "%s(%s), %s 상장…공모가 %s달러" % (item["name"], item["ticker"], where, _price(item["price"]))
    parts = ["%s %s에 %s 상장했어요." % (_day(item["ts"]), where, item["name"])]
    if item.get("price_range"):
        lo, _, hi = item["price_range"].partition("-")
        try:
            lo_f, hi_f = float(lo), float(hi)
            place = "안에서" if lo_f <= item["price"] <= hi_f else "보다 높게" if item["price"] > hi_f else "보다 낮게"
            parts.append("공모가는 %s달러로 희망 범위(%s~%s달러) %s 정해졌어요." % (_price(item["price"]), lo, hi, place))
        except ValueError:
            parts.append("공모가는 %s달러예요." % _price(item["price"]))
    else:
        parts.append("공모가는 %s달러예요." % _price(item["price"]))
    money = []
    if item.get("deal"):
        money.append("공모 규모는 %s" % _usd_big(item["deal"]))
    if item.get("mcap"):
        money.append("상장 시가총액은 %s" % _usd_big(item["mcap"]))
    if money:
        parts.append(", ".join(money) + "예요.")
    return {"id": hashlib.sha1(("ipo:" + item["id"]).encode()).hexdigest()[:16], "source": "개미지티피",
            "category": "재무", "title": title, "summary": " ".join(parts) + " (자료: TradingView)", "url": "",
            "published_at": dt.datetime.now(dt.timezone.utc).isoformat(), "tickers": [item["ticker"]],
            "issues": ["#IPO"], "markets": [], "keyword": "IPO"}


def update(state, now, start, end, *, dividend_fetcher=None, ipo_fetcher=None):
    """Refresh 배당/IPO rows when due. Returns (schedule rows, fresh news, requests used)."""
    rows = state.get("corp") if isinstance(state.get("corp"), list) else []
    last = state.get("corp_fetched_at")
    if last and now - dt.datetime.fromisoformat(last) < EVERY:
        return rows, [], 0
    dividend_fetcher = dividend_fetcher or (lambda: _get(DIVIDEND_API, {"from": start, "to": end, "market": "america"}))
    ipo_fetcher = ipo_fetcher or (lambda: _get(IPO_API, {"from": start, "to": end, "market": "america"}))
    dividends = build_dividends(dividend_fetcher(), start, end)
    ipos = build_ipos(ipo_fetcher(), start, end)
    seen = state.get("corp_seen") if isinstance(state.get("corp_seen"), list) else None
    first = seen is None
    known = set(seen or [])
    news = []
    for item in dividends:
        if item["id"] not in known:
            known.add(item["id"])
            if not first:
                n = dividend_news(item)
                if n:
                    news.append(n)
    for item in ipos:
        key = item["id"] + (":priced" if isinstance(item.get("price"), (int, float)) else "")
        if key in known or not key.endswith(":priced"):
            continue
        known.add(key)
        if not first and dt.timedelta(0) <= now - dt.datetime.fromtimestamp(item["ts"], dt.timezone.utc) <= IPO_NEWS_AGE:
            n = ipo_news(item)
            if n:
                news.append(n)
    state["corp_seen"] = sorted(known)[-2000:]
    state["corp_fetched_at"] = now.isoformat()
    keep = ("id", "kind", "title", "time", "actual", "forecast", "previous")
    rows = [{k: i.get(k) for k in keep} for i in dividends + ipos]
    state["corp"] = rows
    return rows, news, 2
'''
corp = types.ModuleType("corp"); exec(SRC, corp.__dict__)
from backend.us_econ_calendar import window
now = dt.datetime.now(dt.timezone.utc)
start, end = window(now)
div = corp.build_dividends(corp._get(corp.DIVIDEND_API, {"from": start, "to": end, "market": "america"}), start, end)
ipo = corp.build_ipos(corp._get(corp.IPO_API, {"from": start, "to": end, "market": "america"}), start, end)
KST = dt.timezone(dt.timedelta(hours=9))
print("DIVIDEND rows", len(div), "IPO rows", len(ipo))
for r in div[:6] + ipo[:6]:
    t = dt.datetime.fromisoformat(r["time"].replace("Z", "+00:00")).astimezone(KST).strftime("%m-%d")
    print("ROW %s | %s | %s | 발표 %s · 예상 %s · 이전 %s" % (t, {"dividend": "배당락", "ipo": "상장"}[r["kind"]], r["title"], r["actual"], r["forecast"], r["previous"]))
for n in [x for x in (corp.dividend_news(r) for r in div) if x][:5] + [x for x in (corp.ipo_news(r) for r in ipo) if x][:3]:
    print("TITLE", n["title"]); print("BODY ", n["summary"])
