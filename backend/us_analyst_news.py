"""자체 뉴스 3: 투자의견 news from TradingView's own analyst items in the US stock news (Korean).

Two kinds, both already Korean and in a fixed shape, rewritten into our sentence (no AI):
  * broker action  "Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향"
      -> "레딧, Needham 목표주가 110달러로 내렸어요 (150달러→110달러). 투자의견은 매수 유지예요"
  * consensus      "AXT Inc 12개월 목표주가 82.77달러로 하향, 상승 여력 128%"   (FactSet average)
      -> "AXT 평균 목표주가가 82.77달러로 내려갔어요. 상승 여력은 128%예요"
Consensus items still require membership in backend/us_earnings_names.py; broker actions
are not restricted to that list. Both require the company's fundamental country to be US
before publication. The listing exchange alone does not establish the company's country.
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
COMPANY_API = "https://api.tradingviewapi.com/api/market-data/{symbol}/company"
COUNTRY_TTL = dt.timedelta(days=30)
COUNTRY_LOOKUPS_PER_RUN = 2  # bounded additional calls, only for eligible new analyst items
COUNTRY_REQUEST_CEILING = 90  # leave at least 60 requests of the existing 150/day budget for other jobs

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


def company_country(symbol, *, api_key=None, opener=urllib.request.urlopen):
    """Use the issuer's fundamental country, never its listing/market country."""
    api_key = (api_key or os.environ.get("TRADINGVIEW_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("tradingview_key_missing")
    url = COMPANY_API.format(symbol=urllib.parse.quote(symbol, safe=":"))
    request = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=6) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or payload.get("success") is not True:
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("symbol") != symbol:
        return None
    company = data.get("company")
    if not isinstance(company, dict):
        return None
    country = company.get("country_code_fund")
    return country if isinstance(country, str) and re.fullmatch(r"[A-Z]{2}", country) else None


def _copula(word):
    """'유지' -> '유지예요', '하향' -> '하향이에요' (final consonant decides)."""
    from backend.haeyo import _batchim
    return word + ("이에요" if word and _batchim(word[-1]) else "예요")


def _listing_symbol(item):
    for row in item.get("relatedSymbols") or []:
        symbol = str(row.get("symbol") or "")
        exchange, _, ticker = symbol.partition(":")
        if exchange in ("NYSE", "NASDAQ", "AMEX") and ticker:
            return symbol
    return None


def _ticker(item):
    symbol = _listing_symbol(item)
    return symbol.split(":", 1)[1] if symbol else None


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


def new_items(items, state, now, *, country_lookup=None):
    """Publish new analyst items only after verifying issuer country; retry unknowns."""
    seen = state.get("analyst_seen") if isinstance(state.get("analyst_seen"), list) else None
    first = seen is None
    seen = seen or []
    known = set(seen)
    cache = state.get("analyst_country_cache")
    cache = cache if isinstance(cache, dict) else {}
    valid = {}
    for symbol, entry in cache.items():
        if not isinstance(entry, dict):
            continue
        code = entry.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"[A-Z]{2}", code):
            continue
        try:
            age = now - dt.datetime.fromisoformat(entry["checked_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if dt.timedelta(0) <= age < COUNTRY_TTL:
            valid[symbol] = entry
    attempted = {}
    used = 0
    out = []
    lookup = country_lookup or company_country
    for item in items:
        key = str(item.get("id") or "")
        if not key or key in known:
            continue
        row = build(item)
        if row is None or (first and now - dt.datetime.fromisoformat(row["published_at"]) > FIRST_RUN_WINDOW):
            known.add(key)
            seen.append(key)
            continue
        symbol = _listing_symbol(item)
        country = (valid.get(symbol) or {}).get("code")
        if country is None:
            if symbol not in attempted:
                if used >= COUNTRY_LOOKUPS_PER_RUN or state.get("requests", 0) >= COUNTRY_REQUEST_CEILING:
                    continue
                used += 1
                state["requests"] = state.get("requests", 0) + 1
                try:
                    attempted[symbol] = lookup(symbol)
                except Exception as exc:
                    print("[us-analyst-news] country_lookup_error=%s" % type(exc).__name__, flush=True)
                    attempted[symbol] = None
            country = attempted[symbol]
            if not isinstance(country, str) or not re.fullmatch(r"[A-Z]{2}", country):
                continue  # fail closed, do not mark seen; retry on a later hourly fetch
            valid[symbol] = {"code": country, "checked_at": now.isoformat()}
        known.add(key)
        seen.append(key)
        if country == "US":
            out.append(row)
    state["analyst_seen"] = seen[-SEEN_KEEP:]
    state["analyst_country_cache"] = valid
    return out
