"""Dry run (1 stock-news request, no upload): new 투자의견 news text for current TradingView analyst items."""
import os, re, sys, types
sys.path.insert(0, "/opt/gaemigtp-news/app")
for l in open("/var/lib/gaemigtp-news/tradingview.env"):
    m = re.match(r"^([A-Z0-9_]+)=(.*)$", l.strip())
    if m: os.environ[m.group(1)] = m.group(2).strip()
SRC = r'''
"""자체 뉴스 3: 투자의견 news from TradingView's own analyst items in the US stock news (Korean).

Two kinds, both already Korean and in a fixed shape, rewritten into our sentence (no AI):
  * broker action  "Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향"
      -> "레딧, Needham 목표주가 110달러로 내렸어요 (150달러→110달러). 투자의견은 매수 유지예요"
  * consensus      "AXT Inc 12개월 목표주가 82.77달러로 하향, 상승 여력 128%"   (FactSet average)
      -> "AXT 평균 목표주가가 82.77달러로 내려갔어요. 상승 여력은 128%예요"
Consensus items are kept only for the companies in backend/us_earnings_names.py (most are small
caps); broker actions are kept for any US stock (a few a day).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request

API = "https://api.tradingviewapi.com/api/news/stock"
FIRST_RUN_WINDOW = dt.timedelta(hours=6)      # no backlog flood when the job starts
SEEN_KEEP = 600

BROKER = re.compile(
    r"^(?P<firm>[^,]+), (?P<company>.+?) 투자의견 [‘'](?P<from>[^’']+)[’']"
    r"(?:→[‘'](?P<to>[^’']+)[’'])? (?P<act>유지|상향|하향|신규)"
    r"(?:…목표주가 (?:(?P<p0>[\d.,]+)달러→)?(?P<p1>[\d.,]+)달러(?: (?P<pact>상향|하향|유지|제시))?)?")
CONSENSUS = re.compile(
    r"^(?P<company>.+?) 12개월 목표주가 (?P<price>[\d.,]+)달러로 (?P<act>상향|하향), 상승 여력 (?P<upside>-?[\d.,]+)%")


def fetch(*, api_key=None, opener=urllib.request.urlopen):
    api_key = (api_key or os.environ.get("TRADINGVIEW_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("tradingview_key_missing")
    query = urllib.parse.urlencode({"lang": "ko", "market_country": "US"})
    request = urllib.request.Request(API + "?" + query, headers={
        "Authorization": "Bearer " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    items = (data.get("data") or {}).get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("tradingview_bad_response")
    return items


def _copula(word):
    """'유지' -> '유지예요', '하향' -> '하향이에요' (final consonant decides)."""
    from backend.haeyo import _batchim
    return word + ("이에요" if word and _batchim(word[-1]) else "예요")


def _ticker(item):
    for row in item.get("relatedSymbols") or []:
        symbol = str(row.get("symbol") or "")
        exchange, _, ticker = symbol.partition(":")
        if exchange in ("NYSE", "NASDAQ", "AMEX") and ticker:
            return ticker
    return None


def _obj(word):
    """'매수' -> "'매수'를", '비중확대' -> "'비중확대'를", '보유' -> "'보유'를" (final consonant decides)."""
    from backend.haeyo import _batchim
    return "'%s'%s" % (word, "을" if word and _batchim(word[-1]) else "를")


def _ro(word):
    from backend.haeyo import _batchim
    last = word[-1:] if word else ""
    code = (ord(last) - 0xAC00) % 28 if "가" <= last <= "힣" else 0
    return "'%s'%s" % (word, "으로" if code and code != 8 else "로")


def _num(text):
    return float(str(text).replace(",", ""))


def broker_body(name, firm, rating_from, rating_to, act, p0, p1, pact):
    """'Needham, 레딧 목표주가를 150달러에서 110달러로 26.7% 내렸어요. 투자의견 '매수'는 유지했어요.'"""
    out = []
    if p0 and p1 and pact in ("상향", "하향"):
        try:
            pct = ("%.1f" % (abs(_num(p1) - _num(p0)) / _num(p0) * 100)).rstrip("0").rstrip(".") + "% "
        except (ValueError, ZeroDivisionError):
            pct = ""
        out.append("%s, %s 목표주가를 %s달러에서 %s달러로 %s%s." % (
            firm, name, p0, p1, pct, "올렸어요" if pact == "상향" else "내렸어요"))
    elif p1:
        out.append("%s, %s 목표주가 %s달러를 %s." % (firm, name, p1, "새로 제시했어요" if pact == "제시" else "유지했어요"))
    rating_from = (rating_from or "").strip()
    if rating_to:
        verb = "올렸어요" if act == "상향" else "내렸어요" if act == "하향" else "바꿨어요"
        out.append("투자의견은 '%s'에서 %s %s." % (rating_from, _ro(rating_to.strip()), verb))
    elif act == "신규":
        lead = "투자의견" if out else "%s, %s 투자의견" % (firm, name)
        out.append("%s %s 분석을 새로 시작했어요." % (lead, _ro(rating_from)))
    elif rating_from:
        lead = "투자의견" if out else "%s, %s 투자의견" % (firm, name)
        out.append("%s %s 유지했어요." % (lead, _obj(rating_from)))
    return " ".join(out)


def consensus_body(name, price, up, upside):
    """'AXT 평균 목표주가가 82.77달러로 내려갔어요. 현재가보다 128% 높은 수준이에요.'"""
    text = "%s 애널리스트 평균 목표주가가 %s달러로 %s." % (name, price, "올라갔어요" if up else "내려갔어요")
    try:
        u = _num(upside)
        text += " 현재가보다 %s%% %s 수준이에요." % (str(upside).lstrip("-"), "높은" if u >= 0 else "낮은")
    except ValueError:
        pass
    return text


def build(item):
    """One TradingView analyst item -> our news row, or None when it is not one we use."""
    from backend.us_earnings_names import KO
    provider = (item.get("provider") or {}).get("id") or ""
    if not provider.startswith("tradingview"):
        return None
    title = re.sub(r"\s+", " ", item.get("title") or "").strip()
    ticker = _ticker(item)
    published = item.get("published")
    if not ticker or not isinstance(published, (int, float)):
        return None
    when = dt.datetime.fromtimestamp(published, dt.timezone.utc).isoformat()
    m = BROKER.match(title)
    if m:
        name = KO.get(ticker) or m.group("company")
        firm = m.group("firm").strip()
        rating = (m.group("to") or m.group("from")).strip()
        rating_note = ("%s→%s %s" % (m.group("from"), m.group("to"), m.group("act")) if m.group("to")
                       else "%s %s" % (m.group("from"), m.group("act")))
        p0, p1, pact = m.group("p0"), m.group("p1"), m.group("pact")
        if p1 and pact in ("상향", "하향") and p0:
            verb = "올렸어요" if pact == "상향" else "내렸어요"
            text = "%s, %s 목표주가 %s달러로 %s (%s달러→%s달러). 투자의견은 %s" % (
                name, firm, p1, verb, p0, p1, _copula(rating_note))
            keyword = "목표가 상향" if pact == "상향" else "목표가 하향"
        else:
            text = "%s, %s 투자의견 %s" % (name, firm, _copula(rating_note))
            if p1:
                text += " (목표주가 %s달러)" % p1
            keyword = ""
        if m.group("to"):
            keyword = "투자의견 상향" if m.group("act") == "상향" else "투자의견 하향" if m.group("act") == "하향" else keyword
        facts = "증권사 %s · 투자의견 %s%s" % (firm, rating, (" · 목표주가 %s달러" % p1) if p1 else "")
        summary = broker_body(name, firm, m.group("from"), m.group("to"), m.group("act"), p0, p1, pact) + " (" + facts
        source_note = "TradingView"
    else:
        m = CONSENSUS.match(title)
        if not m or ticker not in KO:
            return None
        name = KO[ticker]
        up = m.group("act") == "상향"
        text = "%s 평균 목표주가가 %s달러로 %s. 상승 여력은 %s%%예요" % (
            name, m.group("price"), "올라갔어요" if up else "내려갔어요", m.group("upside"))
        facts = "애널리스트 평균 목표주가 %s달러 · 상승 여력 %s%%" % (m.group("price"), m.group("upside"))
        summary = consensus_body(name, m.group("price"), up, m.group("upside")) + " (" + facts
        keyword = "목표가 상향" if up else "목표가 하향"
        source_note = "FactSet"
    return {
        "id": hashlib.sha1(("analyst:" + str(item.get("id") or title)).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": "투자의견", "title": text,
        "summary": summary + ", 자료: %s)" % source_note, "url": "", "published_at": when,
        "tickers": [ticker], "issues": ["#투자의견"], "markets": [], "keyword": keyword,
    }


def new_items(items, state, now):
    """Rows for analyst items not seen before. The first run only takes recent ones."""
    seen = state.get("analyst_seen") if isinstance(state.get("analyst_seen"), list) else None
    first = seen is None
    seen = seen or []
    known = set(seen)
    out = []
    for item in items:
        key = str(item.get("id") or "")
        if not key or key in known:
            continue
        known.add(key)
        seen.append(key)
        row = build(item)
        if row is None:
            continue
        if first and now - dt.datetime.fromisoformat(row["published_at"]) > FIRST_RUN_WINDOW:
            continue
        out.append(row)
    state["analyst_seen"] = seen[-SEEN_KEEP:]
    return out
'''
mod = types.ModuleType("analyst_new"); exec(SRC, mod.__dict__)
items = mod.fetch()
rows = [r for r in (mod.build(i) for i in items) if r]
print("ANALYST items", len(items), "news", len(rows))
broker = [r for r in rows if "증권사" in r["summary"]][:5]
cons = [r for r in rows if "FactSet" in r["summary"]][:3]
for r in broker + cons:
    print("TITLE", r["title"]); print("BODY ", r["summary"])
