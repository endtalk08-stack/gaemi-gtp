"""자체 뉴스 3: 투자의견 news from TradingView's own analyst items in the US stock news (Korean).

Two kinds, both already Korean and in a fixed shape, rewritten into our sentence (no AI):
  * broker action  "Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향"
      -> "레딧 목표주가 하향"
  * consensus      "AXT Inc 12개월 목표주가 82.77달러로 하향, 상승 여력 128%"   (FactSet average)
      -> "AXT 평균 목표주가 하향"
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


# Analyst-news display names only; unknown brokers keep their original identity.
BROKER_KO = {
    "argus research": "아거스 리서치",
    "b of a securities": "뱅크오브아메리카 증권",
    "b. riley securities": "B. 라일리 증권",
    "bank of america": "뱅크오브아메리카",
    "barclays": "바클레이스",
    "bernstein": "번스타인",
    "bmo capital": "BMO 캐피털",
    "bofa securities": "뱅크오브아메리카 증권",
    "btig": "비티아이지",
    "cantor fitzgerald": "캔터 피츠제럴드",
    "chardan capital": "차단 캐피털",
    "cibc": "씨아이비씨",
    "citigroup": "씨티그룹",
    "citizens": "시티즌스",
    "da davidson": "DA 데이비슨",
    "deutsche bank": "도이치뱅크",
    "evercore isi group": "에버코어 ISI 그룹",
    "freedom broker": "프리덤 브로커",
    "freedom capital markets": "프리덤 캐피털 마켓",
    "goldman sachs": "골드만삭스",
    "guggenheim": "구겐하임",
    "hc wainwright & co.": "HC 웨인라이트",
    "hsbc": "에이치에스비씨",
    "jefferies": "제프리스",
    "jp morgan": "JP모건",
    "jpmorgan": "JP모건",
    "keefe": "키프",
    "keybanc": "키뱅크",
    "lake street": "레이크 스트리트",
    "leerink partners": "리링크 파트너스",
    "lifesci capital": "라이프사이 캐피털",
    "mizuho": "미즈호",
    "moffettnathanson": "모펫네이선슨",
    "morgan stanley": "모건스탠리",
    "needham": "니덤",
    "oppenheimer": "오펜하이머",
    "piper sandler": "파이퍼 샌들러",
    "raymond james": "레이먼드 제임스",
    "rbc capital": "RBC 캐피털",
    "rosenblatt": "로젠블랫",
    "scotiabank": "스코샤뱅크",
    "stephens & co.": "스티븐스",
    "stifel": "스티펄",
    "stonex": "스톤엑스",
    "susquehanna": "서스퀘하나",
    "td cowen": "TD 코웬",
    "tigress financial": "타이그리스 파이낸셜",
    "truist securities": "트루이스트 증권",
    "ubs": "유비에스",
    "wedbush": "웨드부시",
    "wells fargo": "웰스파고",
    "wolfe research": "울프 리서치",
}


def fetch(*, api_key=None, opener=urllib.request.urlopen):
    api_key = (api_key or os.environ.get("TRADINGVIEW_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("tradingview_key_missing")
    from backend.us_stock_news_scope import TRADINGVIEW_NEWS_SYMBOLS
    query = urllib.parse.urlencode({"lang": "ko", "market_country": "US",
                                   "symbol": ",".join(TRADINGVIEW_NEWS_SYMBOLS)})
    request = urllib.request.Request(API + "?" + query, headers={
        "Authorization": "Bearer " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    items = (data.get("data") or {}).get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("tradingview_bad_response")
    return items


def _copula(word):
    """'유지' -> '유지다', '하향' -> '하향이다' (final consonant decides)."""
    from backend.haeyo import _batchim
    return word + ("이다" if word and _batchim(word[-1]) else "다")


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


def _ro_plain(word):
    last = word[-1:] if word else ""
    code = (ord(last) - 0xAC00) % 28 if "가" <= last <= "힣" else 0
    return word + ("으로" if code and code != 8 else "로")


def _topic_particle(word):
    from backend.haeyo import _batchim
    return "은" if word and _batchim(word[-1]) else "는"


def _object_particle(word):
    from backend.haeyo import _batchim
    return "을" if word and _batchim(word[-1]) else "를"


def _num(text):
    return float(str(text).replace(",", ""))


def broker_body(name, firm, rating_from, rating_to, act, p0, p1, pact):
    """One complete, broadcast-ready sentence pair; explicitly distinguish broker from company."""
    out = []
    firm_label = firm + "사" if firm.endswith("증권") else firm + " 증권사"
    if p0 and p1 and pact in ("상향", "하향"):
        try:
            pct = ("%.1f" % (abs(_num(p1) - _num(p0)) / _num(p0) * 100)).rstrip("0").rstrip(".") + "%"
        except (ValueError, ZeroDivisionError):
            pct = ""
        verb = "올렸다" if pact == "상향" else "내렸다"
        out.append("%s가 %s의 목표주가를 %s달러에서 %s달러로 %s%s." % (
            firm_label, name, p0, p1, (pct + " ") if pct else "", verb))
    elif p1:
        if pact == "제시":
            out.append("%s가 %s의 목표주가를 %s달러로 새로 제시했다." % (firm_label, name, p1))
        elif pact == "상향":
            out.append("%s가 %s의 목표주가를 %s달러로 상향했다." % (firm_label, name, p1))
        elif pact == "하향":
            out.append("%s가 %s의 목표주가를 %s달러로 하향했다." % (firm_label, name, p1))
        elif pact == "유지":
            out.append("%s가 %s의 목표주가 %s달러를 유지했다." % (firm_label, name, p1))
        else:
            out.append("%s가 %s의 목표주가를 %s달러로 제시했다." % (firm_label, name, p1))
    rating_from = (rating_from or "").strip()
    rating_to = (rating_to or "").strip()
    lead = "" if out else "%s가 %s에 대한 " % (firm_label, name)
    if rating_to:
        if act == "상향":
            out.append("%s투자의견을 %s에서 %s 높였다." % (lead, rating_from, _ro_plain(rating_to)))
        elif act == "하향":
            out.append("%s투자의견을 %s에서 %s 낮췄다." % (lead, rating_from, _ro_plain(rating_to)))
        else:
            out.append("%s투자의견을 %s에서 %s 변경했다." % (lead, rating_from, _ro_plain(rating_to)))
    elif act == "신규":
        out.append("%s투자의견은 %s 새로 제시했다." % (lead, _ro_plain(rating_from)))
    elif act == "상향":
        out.append("%s투자의견을 %s 상향했다." % (lead, _ro_plain(rating_from)))
    elif act == "하향":
        out.append("%s투자의견을 %s 하향했다." % (lead, _ro_plain(rating_from)))
    elif rating_from:
        if out:
            out.append("투자의견 %s%s 유지했다." % (rating_from, _topic_particle(rating_from)))
        else:
            out.append("%s투자의견 %s%s 유지했다." % (lead, rating_from, _object_particle(rating_from)))
    return " ".join(out)


def consensus_body(name, price, up, upside):
    """'AXT 평균 목표주가가 82.77달러로 내려갔다. 현재가보다 128% 높은 수준이다.'"""
    text = "%s 애널리스트 평균 목표주가가 %s달러로 %s." % (name, price, "올라갔다" if up else "내려갔다")
    try:
        u = _num(upside)
        text += " 현재 주가보다 %s%% %s 수준이다." % (str(upside).lstrip("-"), "높은" if u >= 0 else "낮은")
    except ValueError:
        pass
    return text


def one_issue(act, rating_to, rating_from, p0, p1, pact):
    """The ONE 관련 이슈 of an analyst news item: what changed, with the numbers.
    A rating change beats a target-price change, which beats a new rating, which beats a hold."""
    rating_to, rating_from = (rating_to or "").strip(), (rating_from or "").strip()
    target = ""
    if p1 and pact in ("상향", "하향"):
        try:
            pct = ("%.1f" % (abs(_num(p1) - _num(p0)) / _num(p0) * 100)).rstrip("0").rstrip(".")
            target = "목표주가 %s%% %s" % (pct, pact)
        except (ValueError, ZeroDivisionError, TypeError):
            target = "목표주가 %s달러 %s" % (p1, pact)
    elif p1 and pact in ("유지", "제시"):
        target = "목표주가 %s달러 %s" % (p1, pact)
    if act in ("상향", "하향") and (rating_to or rating_from):
        return "투자의견 %s %s" % (rating_to or rating_from, act)
    if target and pact in ("상향", "하향"):
        return target
    if act == "신규":
        return "신규 투자의견 %s" % (rating_from or rating_to)
    if act == "유지" and (rating_from or rating_to):
        return "투자의견 %s 유지" % (rating_from or rating_to)
    return target or "투자의견"


def analyst_impact(rating_action="", target_action=""):
    """Direction of a reported analyst revision, not a measured stock-price reaction."""
    changes = {v for v in (rating_action, target_action) if v in ("상향", "하향")}
    if len(changes) == 2:
        return "투자의견과 목표주가의 수정 방향이 엇갈려 주가에 미치는 영향을 한쪽으로 판단하기 어렵다."
    if changes == {"상향"}:
        return "이번 상향 조정은 해당 종목의 실적 기대나 투자심리에 긍정적인 영향을 줄 수 있다."
    if changes == {"하향"}:
        return "이번 하향 조정은 해당 종목의 실적 기대나 투자심리에 부정적인 영향을 줄 수 있다."
    return ""


def build(item):
    """One TradingView analyst item -> our news row, or None when it is not one we use."""
    from backend.us_earnings_names import KO
    from backend.us_analyst_names import name_for as analyst_name_for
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
        name = analyst_name_for(ticker, m.group("company"))
        firm = m.group("firm").strip()
        firm = BROKER_KO.get(firm.casefold(), firm)
        rating = (m.group("to") or m.group("from")).strip()
        act = m.group("act")
        p0, p1, pact = m.group("p0"), m.group("p1"), m.group("pact")

        # The title itself is the complete short breaking-news script.
        text = broker_body(name, firm, m.group("from"), m.group("to"), act, p0, p1, pact)

        keyword = "목표가 " + pact if p0 and p1 and pact in ("상향", "하향") else ""
        if m.group("to") and act in ("상향", "하향"):
            keyword = "투자의견 " + act
        source_note = "TradingView"
        issues = [one_issue(act, m.group("to"), m.group("from"), p0, p1, pact)]
        impact = analyst_impact(act if m.group("to") else "", pact if p1 else "")
    else:
        m = CONSENSUS.match(title)
        if not m or ticker not in KO:
            return None
        name = analyst_name_for(ticker, m.group("company"))
        up = m.group("act") == "상향"
        text = consensus_body(name, m.group("price"), up, m.group("upside"))
        keyword = "목표가 상향" if up else "목표가 하향"
        source_note = "FactSet"
        issues = ["평균 목표주가 %s달러 %s" % (m.group("price"), m.group("act"))]
        impact = analyst_impact(target_action=m.group("act"))
    return {
        "id": hashlib.sha1(("analyst:" + str(item.get("id") or title)).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": "투자의견", "title": text,
        "summary": "", "url": "", "published_at": when,
        "data_source": source_note,
        "tickers": [ticker], "issues": issues or ["투자의견"], "markets": [], "keyword": keyword,
        "market_impact": impact,
    }


def new_items(items, state, now, *, allowed_symbols=None):
    """Rows for analyst items not seen before. The first run only takes recent ones."""
    seen = state.get("analyst_seen") if isinstance(state.get("analyst_seen"), list) else None
    first = seen is None
    seen = seen or []
    known = set(seen)
    out = []
    for item in items:
        if allowed_symbols is not None:
            from backend.us_stock_news_scope import canonical_news_symbol
            if canonical_news_symbol(_ticker(item)) not in allowed_symbols:
                continue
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
