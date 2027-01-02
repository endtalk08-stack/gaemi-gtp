"""US economic and earnings calendar for the 주요일정 widget (TradingView Data API, no AI).

The systemd timer checks saved event state every minute. TradingView is called only:
  * for the full economic / earnings schedule refresh (about once an hour),
  * at event-relative offsets (-1, 0, 1, 3, 6, 12, 20, 35, 60, 90, 120, 180 minutes)
    while the event's actual values are still missing,
  * never more than DAILY_REQUESTS times a KST day.
Earnings release polling uses the existing endpoint with up to 50 due symbols per request.
Economic and earnings polling are independent, so one release type cannot block the other.
The existing dividend / IPO and analyst-news refresh paths remain separate.

Own news (R2 news/stocks/us/OWNNEWS.json):
  * economic release news is timestamped when the actual value is received and published;
  * earnings news is created when EPS or revenue first arrives, then enriched in place if the
    other actual value arrives later; its original published_at is preserved;
  * event_time, received_at, published_at and updated_at are separate timestamps.
All generated release text uses templates, not AI.

Only indicators in NAMES are shown under their Korean name. Unknown high-importance names are
translated once and remembered. The Fed's official speeches, testimony and FOMC press-conference
schedule and FOMC minutes are merged into the same ECONCAL object without creating news. Output: R2
news/stocks/us/ECONCAL.json, consumed by GaemiGTPSchedule.setItems().
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.us_indicator_pairs import pair_economic_items
from backend.us_indicator_profiles import indicator_intro

STATE_PATH = Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
ANALYST_TOP100_PATH = Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json")
OBJECT_KEY = "news/stocks/us/ECONCAL.json"
API = "https://api.tradingviewapi.com/api/calendar/economic"
EARNINGS_API = "https://api.tradingviewapi.com/api/calendar/earnings"
FED_CALENDAR_URL = "https://www.federalreserve.gov/newsevents/{year}-{month}.htm"
FED_MONTH_NAMES = ("january", "february", "march", "april", "may", "june",
                   "july", "august", "september", "october", "november", "december")
FED_TIMEZONE = ZoneInfo("America/New_York")
FED_CALENDAR_FORMAT_VERSION = 2  # Include official FOMC minutes on the next existing timer tick.
FED_SPEAKER_NAMES = {
    "Jerome H. Powell": "제롬 파월", "Jerome Powell": "제롬 파월",
    "Kevin Warsh": "케빈 워시", "Michelle W. Bowman": "미셸 보먼",
    "Lisa D. Cook": "리사 쿡", "Christopher J. Waller": "크리스토퍼 월러",
    "Philip N. Jefferson": "필립 제퍼슨", "Michael S. Barr": "마이클 바",
    "Mary C. Daly": "메리 데일리", "Austan D. Goolsbee": "오스턴 굴스비",
    "Neel Kashkari": "닐 카시카리", "Raphael W. Bostic": "라파엘 보스틱",
    "Beth M. Hammack": "베스 해맥", "Lorie K. Logan": "로리 로건",
    "Tom Barkin": "톰 바킨", "Thomas I. Barkin": "톰 바킨",
    "John C. Williams": "존 윌리엄스", "John Williams": "존 윌리엄스",
    "Alberto Musalem": "알베르토 무살렘",
}
TRUMP_CALENDAR_URL = "https://media-cdn.rollcall.com/rss/json/trump/calendar-{month}-{year}.json"
FED_WEEKLY_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FED_WEEKLY_TITLE = re.compile(
    r"^(?:FOMC Member|Fed(?: Chair| Governor| Vice Chair)?) (.+?) (Speaks|Testifies)$",
    re.IGNORECASE,
)
# Earnings: companies in backend/us_earnings_names.py (US companies, plus TSMC and ASML).
EARNINGS_EXCHANGES = {"NYSE", "NASDAQ", "AMEX", "NYSE ARCA"}
KST = dt.timezone(dt.timedelta(hours=9))
HOURLY = dt.timedelta(minutes=58)
# The timer checks local state every minute; TradingView is called only at these
# event-relative offsets. A late first discovery is polled immediately, then resumes
# at the next future offset instead of replaying missed requests.
POLL_OFFSETS_MINUTES = (-1, 0, 1, 3, 6, 12, 20, 35, 60, 90, 120, 180)
# Earnings with a known release time: TradingView usually fills results 6-12 minutes after the
# release, but MU 2026-12-18 took over 20, and the 20→35 gap delayed its news to +35 minutes.
# Check every 2 minutes until +40, then the usual long offsets. A company stops being polled as
# soon as its results arrive (_needs_earnings_actual). 시간 미정 rows keep POLL_OFFSETS_MINUTES.
EARNINGS_POLL_OFFSETS_MINUTES = (-1, 0) + tuple(range(2, 41, 2)) + (60, 90, 120, 180)
# 시간 미정 earnings: TradingView's clock is only a stand-in (ORCL 2026-12-14 sat at 12:00 UTC), so
# event-relative offsets poll at the wrong hour. Instead check every 10 minutes during the usual
# release hours on that New York date: 장 후 16:00-19:00, 장 전 06:30-09:30. Rows with no 장 전/후
# stay on the hourly refresh. Stop when results arrive, and leave room in the daily cap for the
# economic calendar.
EARNINGS_TBD_POLL_EVERY = dt.timedelta(minutes=10)
EARNINGS_TBD_POLL_WINDOWS = {"after": ((16, 0), (19, 0)), "before": ((6, 30), (9, 30))}
EARNINGS_TBD_POLL_RESERVE = 30
POLL_MAX_AGE = dt.timedelta(hours=3)
REFRESH_RETRY = dt.timedelta(minutes=5)
DAILY_REQUESTS = 150

# English indicator -> Korean name. Edition suffixes (Adv, Prel, Final, ...) are handled below.
NAMES = {
    "Non Farm Payrolls": "비농업 고용", "Unemployment Rate": "실업률",
    "Average Hourly Earnings MoM": "시간당 평균임금 (전월비)", "Average Hourly Earnings YoY": "시간당 평균임금 (전년비)",
    "Participation Rate": "경제활동참가율", "ADP Employment Change": "ADP 민간고용",
    "Initial Jobless Claims": "신규 실업수당 청구", "Continuing Jobless Claims": "연속 실업수당 청구",
    "JOLTs Job Openings": "JOLTs 구인건수", "Nonfarm Productivity QoQ": "비농업 생산성",
    "Unit Labour Costs QoQ": "단위노동비용",
    "Inflation Rate YoY": "소비자물가(CPI) (전년비)", "Inflation Rate MoM": "소비자물가(CPI) (전월비)",
    "Core Inflation Rate YoY": "근원 CPI (전년비)", "Core Inflation Rate MoM": "근원 CPI (전월비)",
    "PPI MoM": "생산자물가(PPI) (전월비)", "PPI YoY": "생산자물가(PPI) (전년비)",
    "Core PPI MoM": "근원 PPI (전월비)", "Core PPI YoY": "근원 PPI (전년비)",
    "PCE Price Index MoM": "PCE 물가 (전월비)", "PCE Price Index YoY": "PCE 물가 (전년비)",
    "Core PCE Price Index MoM": "근원 PCE (전월비)", "Core PCE Price Index YoY": "근원 PCE (전년비)",
    "Personal Income MoM": "개인소득", "Personal Spending MoM": "개인소비",
    "GDP Growth Rate QoQ": "GDP 성장률", "GDP Price Index QoQ": "GDP 물가지수",
    "Retail Sales MoM": "소매판매 (전월비)", "Retail Sales Ex Autos MoM": "소매판매 (자동차 제외)",
    "Retail Sales YoY": "소매판매 (전년비)",
    "ISM Manufacturing PMI": "ISM 제조업 PMI", "ISM Services PMI": "ISM 서비스업 PMI",
    "S&P Global Manufacturing PMI": "S&P 제조업 PMI", "S&P Global Services PMI": "S&P 서비스업 PMI",
    "S&P Global Composite PMI": "S&P 종합 PMI", "Chicago PMI": "시카고 PMI",
    "Philadelphia Fed Manufacturing Index": "필라델피아 연은 제조업지수",
    "NY Empire State Manufacturing Index": "뉴욕 엠파이어 제조업지수",
    "Dallas Fed Manufacturing Index": "댈러스 연은 제조업지수",
    "Durable Goods Orders MoM": "내구재 주문", "Durable Goods Orders Ex Transp MoM": "내구재 주문 (운송 제외)",
    "Factory Orders MoM": "공장 주문", "Industrial Production MoM": "산업생산",
    "Housing Starts": "주택착공", "Building Permits": "건축허가", "New Home Sales": "신규주택판매",
    "Existing Home Sales": "기존주택판매", "Pending Home Sales MoM": "잠정주택판매",
    "CB Consumer Confidence": "소비자신뢰지수 (컨퍼런스보드)",
    "Michigan Consumer Sentiment": "미시간대 소비자심리",
    "Michigan 1 Year Inflation Expectations": "미시간대 1년 기대인플레이션",
    "Goods Trade Balance": "상품수지", "Balance of Trade": "무역수지", "Monthly Budget Statement": "월간 재정수지",
    "Fed Interest Rate Decision": "연준 기준금리 결정", "FOMC Minutes": "FOMC 의사록",
    "FOMC Economic Projections": "FOMC 경제전망", "Fed Chair Powell Speech": "파월 의장 연설",
    "Fed Press Conference": "연준 기자회견",
    "EIA Crude Oil Stocks Change": "EIA 원유재고",
    "2-Year Note Auction": "2년물 국채 입찰", "10-Year Note Auction": "10년물 국채 입찰",
    "30-Year Bond Auction": "30년물 국채 입찰",
}
EDITIONS = [(" Adv", "속보"), (" Flash", "속보"), (" Prel", "예비"), (" 2nd Est", "잠정"), (" 3rd Est", "확정"),
            (" Final", "확정")]


def korean_name(title, cache):
    """'Goods Trade Balance Adv' -> '상품수지 (속보)'; None when the indicator is not in the list."""
    title = re.sub(r"\s+", " ", title or "").strip()
    edition = ""
    for suffix, label in EDITIONS:
        if title.endswith(suffix):
            title, edition = title[: -len(suffix)], label
            break
    name = NAMES.get(title) or cache.get(title)
    if not name:
        return None
    return name + (" (" + edition + ")" if edition else "")


def fmt(value, scale, unit):
    """0.6 % -> '0.6%', -149.5 B $ -> '-149.5B', 90 K -> '90K'."""
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    text = ("%.3f" % number).rstrip("0").rstrip(".")
    return text + (scale or "") + ("%" if unit == "%" else "")


def window(now):
    """This month from the 1st (KST) for 40 days, the API's longest span."""
    local = now.astimezone(KST)
    start = dt.datetime(local.year, local.month, 1, tzinfo=KST)
    return int(start.timestamp()), int((start + dt.timedelta(days=40)).timestamp()) - 1


def fetch(now, *, api_key=None, opener=urllib.request.urlopen):
    api_key = (api_key or os.environ.get("TRADINGVIEW_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("tradingview_key_missing")
    start, end = window(now)
    query = {"from": start, "to": end, "countries": "US", "min_importance": 0}
    request = urllib.request.Request(API + "?" + urllib.parse.urlencode(query), headers={
        "Authorization": "Bearer " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    rows = (data.get("data") or {}).get("result") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError("tradingview_bad_response")
    return rows


def fetch_earnings(now, *, symbols=None, api_key=None, opener=urllib.request.urlopen):
    """Fetch the full US calendar hourly, or only due symbols during release tracking.

    TradingView accepts up to 50 comma-separated symbols on the existing earnings endpoint.
    """
    api_key = (api_key or os.environ.get("TRADINGVIEW_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("tradingview_key_missing")
    start, end = window(now)
    query = {"from": start, "to": end}
    if symbols:
        symbols = sorted({str(symbol).strip() for symbol in symbols if str(symbol).strip()})
        if not symbols:
            raise ValueError("empty_earnings_symbols")
        if len(symbols) > 50:
            raise ValueError("too_many_earnings_symbols")
        query["symbols"] = ",".join(symbols)
    else:
        query["market"] = "america"
    request = urllib.request.Request(EARNINGS_API + "?" + urllib.parse.urlencode(query), headers={
        "Authorization": "Bearer " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=40) as response:
        data = json.load(response)
    rows = (data.get("data") or {}).get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError("tradingview_bad_response")
    return rows


class _FedCalendarHTML(HTMLParser):
    """Extract readable text from the Fed's monthly calendar without third-party packages."""
    BLOCK_TAGS = {
        "a", "article", "br", "dd", "div", "dl", "dt", "footer", "h1", "h2", "h3", "h4",
        "h5", "h6", "header", "hr", "li", "main", "ol", "p", "section", "td", "th", "tr", "ul",
    }
    SKIP_TAGS = {"script", "style", "noscript", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_stack = []

    def handle_starttag(self, tag, attrs):
        if self.skip_stack:
            if tag in self.SKIP_TAGS:
                self.skip_stack.append(tag)
            return
        if tag in self.SKIP_TAGS:
            self.skip_stack.append(tag)
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.skip_stack:
            if tag == self.skip_stack[-1]:
                self.skip_stack.pop()
            return
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if not self.skip_stack:
            self.parts.append(data)


def fetch_fed_calendar(now, *, opener=urllib.request.urlopen):
    """Fetch the current and next KST month from the Fed's official monthly calendar pages."""
    local = now.astimezone(KST)
    months = []
    year, month = local.year, local.month
    for _ in range(2):
        months.append((year, month))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1

    pages = []
    for index, (year, month) in enumerate(months):
        month_name = FED_MONTH_NAMES[month - 1]
        url = FED_CALENDAR_URL.format(year=year, month=month_name)
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; gaemiGTP-calendar/1.0)",
            "Accept": "text/html",
        })
        try:
            with opener(request, timeout=25) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            # The next month may not have been published by the Fed yet.
            if index == 1 and exc.code == 404:
                continue
            raise
        pages.append({"year": year, "month": month, "html": body.decode("utf-8", "replace")})
    if not pages:
        raise RuntimeError("fed_calendar_unavailable")
    return pages


def _fed_text_lines(page):
    parser = _FedCalendarHTML()
    parser.feed(page or "")
    text = "".join(parser.parts)
    return [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]


FED_SECTION_HEADINGS = (
    "Speeches", "Testimony", "FOMC Meetings", "Board Meetings", "Statistical Releases", "Other",
)
FED_TIME_RE = re.compile(r"^(?P<hour>\d{1,2}):(?P<minute>\d{2})\s*(?P<ampm>[ap])\.?\s*m\.?$", re.I)
FED_DAYS_RE = re.compile(r"^(?:[1-9]|[12]\d|3[01])(?:\s*,\s*(?:[1-9]|[12]\d|3[01]))*$")


def _fed_section(lines, heading):
    """Return the section whose heading is followed by the Fed calendar's Time/Release Date labels."""
    for index, line in enumerate(lines):
        if line.casefold() != heading.casefold():
            continue
        if not any(value in {"Time:", "Release Date(s):"} for value in lines[index + 1:index + 10]):
            continue
        end = next((j for j in range(index + 1, len(lines)) if lines[j] in FED_SECTION_HEADINGS), len(lines))
        return lines[index + 1:end]
    return []


def _fed_records(lines):
    """Read time -> event text -> day-number blocks from a monthly Fed calendar section."""
    records, current = [], None
    for line in lines:
        match = FED_TIME_RE.fullmatch(line)
        if match:
            if current:
                records.append(current)
            current = {"hour": int(match.group("hour")), "minute": int(match.group("minute")),
                       "ampm": match.group("ampm").lower(), "lines": [], "days": []}
            continue
        if current is None:
            continue
        if FED_DAYS_RE.fullmatch(line):
            current["days"] = [int(value.strip()) for value in line.split(",")]
            records.append(current)
            current = None
            continue
        if line.casefold() not in {"watch live", "watch video", "video", "audio"}:
            current["lines"].append(line)
    if current:
        records.append(current)
    return records


def _fed_speaker(raw_title):
    text = re.sub(
        r"^(?:speech|testimony|discussion|remarks|opening remarks|conversation|panel discussion|fireside chat)"
        r"\s*(?:[-:]\s*|by\s+)", "", raw_title or "", flags=re.I,
    ).strip()
    text = re.sub(
        r"^(?:by\s+)?(?:Vice Chair for Supervision|Vice Chair|Chairman|Chair|Governor|President)\s+",
        "", text, flags=re.I,
    ).strip(" -:")
    for english, korean in sorted(FED_SPEAKER_NAMES.items(), key=lambda pair: len(pair[0]), reverse=True):
        if english.casefold() in text.casefold():
            return korean
    return text[:80]


def build_fed_events(pages, now):
    """Convert official Fed speech, testimony, press-conference and minutes rows to UTC items."""
    start, end = window(now)
    out, seen = [], set()
    for page in pages or []:
        year, month = int(page["year"]), int(page["month"])
        lines = _fed_text_lines(page.get("html", ""))
        if (not any("calendar" in line.casefold() for line in lines)
                or not any(str(year) in line for line in lines)
                or not any(line in FED_SECTION_HEADINGS for line in lines)):
            raise RuntimeError("fed_calendar_unexpected_page")
        for heading, section_event_type in (("Speeches", "speech"), ("Testimony", "testimony"),
                                            ("FOMC Meetings", "fomc")):
            for record in _fed_records(_fed_section(lines, heading)):
                event_type = section_event_type
                raw_lines = record["lines"]
                raw_title = raw_lines[0] if raw_lines else ""
                block_text = " ".join(raw_lines)
                if section_event_type == "fomc":
                    speaker = ""
                    if re.fullmatch(r"FOMC\s+Minutes", raw_title, re.I):
                        event_type, title = "fomc_minutes", "FOMC 의사록"
                    elif re.search(r"\bFOMC\s+Press\s+Conference\b", block_text, re.I):
                        event_type, title = "fomc_press_conference", "연준 기자회견"
                    else:
                        continue
                else:
                    if not raw_title:
                        continue
                    speaker = _fed_speaker(raw_title)
                    if event_type == "testimony":
                        title = "연준 의회 증언" + ((" · " + speaker) if speaker else "")
                    else:
                        if re.match(r"^(discussion|conversation|panel discussion|fireside chat)\b", raw_title, re.I):
                            label = "연준 대담"
                        elif re.search(r"\bopening remarks\b", block_text, re.I):
                            label = "연준 개회사"
                        else:
                            label = "연준 연설"
                        title = label + ((" · " + speaker) if speaker else "")
                detail = " · ".join(raw_lines[1:])[:600]
                hour = record["hour"] % 12 + (12 if record["ampm"] == "p" else 0)
                for day in record["days"]:
                    try:
                        local = dt.datetime(year, month, day, hour, record["minute"], tzinfo=FED_TIMEZONE)
                    except ValueError:
                        continue
                    timestamp = int(local.timestamp())
                    if not start <= timestamp <= end:
                        continue
                    utc = local.astimezone(dt.timezone.utc)
                    time = utc.isoformat(timespec="seconds").replace("+00:00", "Z")
                    identity = "%s|%s|%s" % (event_type, time, raw_title)
                    event_id = "fed:" + hashlib.sha1(identity.encode("utf-8")).hexdigest()[:20]
                    if event_id in seen:
                        continue
                    seen.add(event_id)
                    out.append({
                        "id": event_id, "kind": "fed_event", "event_type": event_type,
                        "time": time, "title": title, "speaker": speaker,
                        "detail": detail, "source": "연준 공식 일정", "importance": 3,
                    })
    return sorted(out, key=lambda item: item["time"])


def eps(value):
    try:
        return "%.2f" % float(value)
    except (TypeError, ValueError):
        return None


def earnings_time_tbd(when, session):
    """True when TradingView's clock is only a stand-in, not the real release time.

    TradingView gives a date with a clock even before a company sets the time (ORCL 2026-12-14
    came as 12:00 UTC = 21:00 KST, while Oracle reports after the US close). A clock that
    contradicts 장 전/장 후, or exactly 12:00 UTC with no session, is treated as 시간 미정.
    """
    ny = dt.datetime.fromtimestamp(when, FED_TIMEZONE)
    minutes = ny.hour * 60 + ny.minute
    if session == "after":
        return minutes < 16 * 60
    if session == "before":
        return minutes >= 9 * 60 + 30
    utc = dt.datetime.fromtimestamp(when, dt.timezone.utc)
    return (utc.hour, utc.minute, utc.second) == (12, 0, 0)


def build_earnings(rows, now):
    """Reported (this window) and upcoming releases -> widget rows. release time 1 = 장 후, -1 = 장 전."""
    from backend.us_earnings_names import KO, name_for
    start, end = window(now)
    sessions = {1: "after", -1: "before"}
    out, seen = [], set()
    for row in sorted(rows, key=lambda r: -(r.get("market_cap_basic") or 0)):
        symbol = str(row.get("symbol") or "")
        exchange, _, ticker = symbol.partition(":")
        # US companies in our list only (market=america also lists Canadian banks, Toyota, ...).
        if exchange not in EARNINGS_EXCHANGES or ticker not in KO:
            continue
        name = name_for(symbol, row.get("description"))
        events = [(row.get("earnings_release_date"), row.get("earnings_release_time"), row.get("earnings_per_share_fq"),
                   row.get("earnings_per_share_forecast_fq"), row.get("revenue_fq"), row.get("revenue_forecast_fq")),
                  (row.get("earnings_release_next_date"), row.get("earnings_release_next_time"), None,
                   row.get("earnings_per_share_forecast_next_fq"), None, row.get("revenue_forecast_next_fq"))]
        for when, session, actual, forecast, revenue, revenue_forecast in events:
            if not isinstance(when, (int, float)) or not start <= when <= end:
                continue
            day = dt.datetime.fromtimestamp(when, KST).date().isoformat()
            if (name, day) in seen:          # e.g. BRK.A and BRK.B, or the same date twice
                continue
            seen.add((name, day))
            out.append({"id": "er:" + ticker + ":" + day, "kind": "earnings", "title": name,
                        "time": dt.datetime.fromtimestamp(when, dt.timezone.utc).isoformat().replace("+00:00", "Z"),
                        "session": sessions.get(session), "eps_actual": eps(actual), "eps_forecast": eps(forecast),
                        # Keep the exchange-qualified symbol for targeted event polling.
                        "symbol": symbol, "ticker": ticker, "revenue": revenue,
                        "revenue_forecast": revenue_forecast})
            if earnings_time_tbd(when, sessions.get(session)):
                out[-1]["time_tbd"] = True
            if actual is not None:
                # The quarter after the one just reported (shown in the 실적 발표 news body).
                nxt = row.get("earnings_release_next_date")
                out[-1].update(next_eps_forecast=eps(row.get("earnings_per_share_forecast_next_fq")),
                               next_revenue_forecast=row.get("revenue_forecast_next_fq"),
                               next_date=dt.datetime.fromtimestamp(nxt, KST).date().isoformat()
                               if isinstance(nxt, (int, float)) else None)
    return sorted(out, key=lambda i: i["time"])


def build(rows, cache, translate_names=None):
    """API rows -> widget items. High-importance unknown names are translated once (cache)."""
    unknown = sorted({re.sub(r"\s+", " ", r.get("title") or "").strip() for r in rows
                      if r.get("importance") == 1 and korean_name(r.get("title"), cache) is None})
    if unknown and translate_names:
        try:
            for english, korean in zip(unknown, translate_names(unknown)):
                cache[english] = korean
        except Exception as exc:
            print("[us-econ-calendar] translate_error=%s" % (str(exc) or type(exc).__name__), flush=True)
    items = []
    for row in rows:
        name = korean_name(row.get("title"), cache) or (cache.get(row.get("title")) if row.get("importance") == 1 else None)
        when = row.get("date")
        if not name or not isinstance(when, str):
            continue
        items.append({
            "id": str(row.get("id") or ""), "time": when, "title": name,
            "importance": 3 if row.get("importance") == 1 else 2,
            "actual": fmt(row.get("actual"), row.get("scale"), row.get("unit")),
            "forecast": fmt(row.get("forecast"), row.get("scale"), row.get("unit")),
            "previous": fmt(row.get("previous"), row.get("scale"), row.get("unit")),
            # For the release news (not shown by the schedule widget).
            "en": re.sub(r"\s+", " ", row.get("title") or "").strip(),
            "raw": {"actual": row.get("actual"), "forecast": row.get("forecast"), "previous": row.get("previous"),
                    "scale": row.get("scale"), "unit": row.get("unit")},
        })
    return sorted(items, key=lambda i: i["time"])


# ---- 경제지표 발표 뉴스: our own one-line news when a release arrives (template, no AI) ----
NEWS_KEY = "news/stocks/us/OWNNEWS.json"
NEWS_WINDOW = dt.timedelta(hours=3)      # only releases this recent become news (no backlog flood)
NEWS_KEEP = 200
# 투자의견 arrives ~190 a day and used to push 실적/지표 out of the 200 list within hours.
# Keep at most this many 투자의견 rows; every other own news row stays for OTHER_NEWS_DAYS.
ANALYST_KEEP = 150
OTHER_NEWS_DAYS = dt.timedelta(hours=24)
FED_OWN_NEWS_KEEP_DAYS = dt.timedelta(hours=24)
# 큰 옵션 거래 rows (backend/us_option_flow_news.py, up to ~40 a day) keep their own room so
# they never push 실적/지표/일정 rows out of the NEWS_KEEP list.
OPTION_FLOW_KEEP = 80
SCALES = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}


def ko_number(value, scale, unit):
    """Readable Korean number: 90 K -> '9만', 195 K -> '19만 5천', -149.5 B $ -> '-1,495억 달러', 0.3 % -> '0.3%'."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if unit == "%":
        return ("%.2f" % number).rstrip("0").rstrip(".") + "%"
    n = number * SCALES.get(scale or "", 1)
    sign, n = ("-" if n < 0 else ""), abs(n)
    if n >= 1e12:
        text = ("%.1f" % (n / 1e12)).rstrip("0").rstrip(".") + "조"
    elif n >= 1e10:
        text = "{:,}".format(int(round(n / 1e8))) + "억"
    elif n >= 1e8:                       # under 100억: one decimal (16.6억 vs 17억 keeps % gaps readable)
        text = ("%.1f" % (n / 1e8)).rstrip("0").rstrip(".") + "억"
    elif n >= 1e4:
        man, cheon = int(n // 1e4), int(round((n % 1e4) / 1e3))
        if cheon == 10:
            man, cheon = man + 1, 0
        text = "%d만" % man + (" %d천" % cheon if cheon else "")
    else:
        text = ("%.3f" % n).rstrip("0").rstrip(".")
    return sign + text + (" 달러" if unit == "$" else "")


def _diff_text(a, b, raw):
    """Size of a gap: 3만 (33%) for levels, 0.2%p for rates."""
    unit, scale = raw.get("unit"), raw.get("scale")
    if unit == "%":
        return ("%.2f" % abs(a - b)).rstrip("0").rstrip(".") + "%p"
    gap = ko_number(abs(a - b), scale, unit)
    if b and gap:
        return "%s(%s%%)" % (gap, ("%.1f" % (abs(a - b) / abs(b) * 100)).rstrip("0").rstrip("."))
    return gap or ""


def _signed_gap(raw):
    """Actual minus forecast with its sign: '+2.7', '-3만', '+0.1%p'; '' when it cannot be told."""
    try:
        a, f = float(raw.get("actual")), float(raw.get("forecast"))
    except (TypeError, ValueError):
        return ""
    if a == f:
        return ""
    if raw.get("unit") == "%":
        return ("%+.2f" % (a - f)).rstrip("0").rstrip(".") + "%p"
    gap = ko_number(a - f, raw.get("scale"), raw.get("unit"))
    return ("" if not gap else gap if gap.startswith("-") else "+" + gap)


def _ro(text):
    """'12만' -> '12만으로', '3%' -> '3%로', '-1,495억 달러' -> '-1,495억 달러로' (as read aloud)."""
    last = (text or "").rstrip()[-1:]
    if last.isdigit():
        return text + ("으로" if last in "036" else "로")
    if "가" <= last <= "힣":
        code = (ord(last) - 0xAC00) % 28
        return text + ("으로" if code and code != 8 else "로")     # 8 = ㄹ
    return text + "로"


def _gwa(text):
    """'(16만 5천)' -> '과', '(0.5%)' -> '와' (as read aloud)."""
    last = (text or "").rstrip(") ")[-1:]
    if last.isdigit():
        return "과" if last in "013678" else "와"
    if "가" <= last <= "힣":
        return "과" if (ord(last) - 0xAC00) % 28 else "와"
    return "와"


def release_body(name, raw, actual, forecast, previous):
    """Two plain sentences: against the forecast, then against the previous release."""
    from backend.haeyo import _batchim
    topic = _topic(name)
    out = []
    try:
        a = float(raw.get("actual"))
    except (TypeError, ValueError):
        return "%s %s 발표됐다." % (topic, _ro(actual))
    try:
        f = float(raw.get("forecast"))
        if a == f:
            out.append("%s %s 예상과 같았다." % (topic, _ro(actual)))
        else:
            out.append("%s %s 예상(%s)보다 %s %s." % (topic, _ro(actual), forecast, _diff_text(a, f, raw),
                                                    "높았다" if a > f else "낮았다"))
    except (TypeError, ValueError):
        out.append("%s %s 발표됐다." % (topic, _ro(actual)))
    try:
        b = float(raw.get("previous"))
        if a == b:
            out.append("이전(%s)%s 같았다." % (previous, _gwa(previous)))
        else:
            out.append("이전(%s)보다 %s %s." % (previous, _diff_text(a, b, raw), "높아졌다" if a > b else "낮아졌다"))
    except (TypeError, ValueError):
        pass
    return " ".join(out)


# 키워드: what the release means, not just "예상 상회" (owner request 2026-12-04).
# English indicator -> (keyword when above the forecast, keyword when below).
_JOBS = ("고용 호조", "고용 둔화")
_CLAIMS = ("고용 둔화", "고용 견조")
_MFG = ("제조업 경기 호조", "제조업 경기 부진")
_SVC = ("서비스업 경기 호조", "서비스업 경기 부진")
_HOUSING = ("주택 경기 호조", "주택 경기 부진")
_SENTIMENT = ("소비심리 개선", "소비심리 악화")
_RETAIL = ("소비 호조", "소비 부진")
_CPI = ("물가 부담", "물가 둔화")
MEANING = {
    "Non Farm Payrolls": _JOBS, "Unemployment Rate": _CLAIMS,
    "Average Hourly Earnings MoM": ("임금 상승 부담", "임금 둔화"), "Average Hourly Earnings YoY": ("임금 상승 부담", "임금 둔화"),
    "Participation Rate": ("경제활동참가 증가", "경제활동참가 감소"), "ADP Employment Change": ("민간고용 호조", "민간고용 둔화"),
    "Initial Jobless Claims": _CLAIMS, "Continuing Jobless Claims": _CLAIMS,
    "JOLTs Job Openings": ("구인 증가", "구인 감소"), "Nonfarm Productivity QoQ": ("생산성 개선", "생산성 둔화"),
    "Unit Labour Costs QoQ": ("인건비 부담", "인건비 둔화"),
    "Inflation Rate YoY": _CPI, "Inflation Rate MoM": _CPI,
    "Core Inflation Rate YoY": ("근원물가 부담", "근원물가 둔화"), "Core Inflation Rate MoM": ("근원물가 부담", "근원물가 둔화"),
    "PPI MoM": ("생산자물가 부담", "생산자물가 둔화"), "PPI YoY": ("생산자물가 부담", "생산자물가 둔화"),
    "Core PPI MoM": ("생산자물가 부담", "생산자물가 둔화"), "Core PPI YoY": ("생산자물가 부담", "생산자물가 둔화"),
    "PCE Price Index MoM": ("PCE 물가 부담", "PCE 물가 둔화"), "PCE Price Index YoY": ("PCE 물가 부담", "PCE 물가 둔화"),
    "Core PCE Price Index MoM": ("근원 PCE 부담", "근원 PCE 둔화"), "Core PCE Price Index YoY": ("근원 PCE 부담", "근원 PCE 둔화"),
    "GDP Price Index QoQ": _CPI, "Michigan 1 Year Inflation Expectations": ("기대인플레 상승", "기대인플레 하락"),
    "Personal Income MoM": ("소득 증가", "소득 둔화"), "Personal Spending MoM": _RETAIL,
    "GDP Growth Rate QoQ": ("성장 호조", "성장 둔화"),
    "Retail Sales MoM": _RETAIL, "Retail Sales Ex Autos MoM": _RETAIL, "Retail Sales YoY": _RETAIL,
    "ISM Manufacturing PMI": _MFG, "S&P Global Manufacturing PMI": _MFG, "Chicago PMI": _MFG,
    "Philadelphia Fed Manufacturing Index": _MFG, "NY Empire State Manufacturing Index": _MFG,
    "Dallas Fed Manufacturing Index": _MFG,
    "ISM Services PMI": _SVC, "S&P Global Services PMI": _SVC, "S&P Global Composite PMI": ("경기 호조", "경기 부진"),
    "Durable Goods Orders MoM": ("내구재 주문 호조", "내구재 주문 부진"),
    "Durable Goods Orders Ex Transp MoM": ("내구재 주문 호조", "내구재 주문 부진"),
    "Factory Orders MoM": ("공장 주문 호조", "공장 주문 부진"), "Industrial Production MoM": ("산업생산 호조", "산업생산 부진"),
    "Housing Starts": _HOUSING, "Building Permits": _HOUSING, "New Home Sales": _HOUSING,
    "Existing Home Sales": _HOUSING, "Pending Home Sales MoM": _HOUSING,
    "CB Consumer Confidence": _SENTIMENT, "Michigan Consumer Sentiment": _SENTIMENT,
    "Goods Trade Balance": ("무역적자 축소", "무역적자 확대"), "Balance of Trade": ("무역적자 축소", "무역적자 확대"),
    "Monthly Budget Statement": ("재정적자 축소", "재정적자 확대"),
    "EIA Crude Oil Stocks Change": ("원유 재고 증가", "원유 재고 감소"),
}
# Markets a release is shown on, when not the 지표 default (나스닥100, 미 국채, 달러).
RELEASE_MARKETS = {"EIA Crude Oil Stocks Change": ["WTI 유가"]}


def _base_name(en):
    en = re.sub(r"\s+", " ", en or "").strip()
    for suffix, _label in EDITIONS:
        if en.endswith(suffix):
            return en[: -len(suffix)]
    return en


def release_keyword(item, raw):
    """'고용 견조' for jobless claims below the forecast; '…예상 부합' / '…발표' otherwise."""
    short = re.sub(r"\s*\([^)]*\)", "", item["title"]).strip()
    base = _base_name(item.get("en"))
    try:
        a = float(raw.get("actual"))
    except (TypeError, ValueError):
        return short + " 발표"
    if base == "Fed Interest Rate Decision":
        try:
            b = float(raw.get("previous"))
        except (TypeError, ValueError):
            return short + " 발표"
        return "금리 인상" if a > b else "금리 인하" if a < b else "금리 동결"
    meaning = MEANING.get(base)
    try:
        f = float(raw.get("forecast"))
    except (TypeError, ValueError):
        # No forecast: compare with the previous release when we know what the number means.
        try:
            b = float(raw.get("previous"))
        except (TypeError, ValueError):
            return short + " 발표"
        if not meaning or a == b:
            return short + " 발표"
        return meaning[0] if a > b else meaning[1]
    if a == f:
        return short + " 예상 부합"
    if meaning:
        return meaning[0] if a > f else meaning[1]
    return short + (" 예상 상회" if a > f else " 예상 하회")


def _surprise_sign(raw):
    """Only a finite actual/forecast comparison can support a directional explanation."""
    try:
        actual, forecast = float(raw.get("actual")), float(raw.get("forecast"))
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(actual) or not math.isfinite(forecast):
        return 0
    return (actual > forecast) - (actual < forecast)


def indicator_impact(item):
    """Conditional economic transmission, never a claim about actual market moves."""
    periods = item.get("periods") or [item]
    # Do not infer the missing half of a paired report.
    signs = [_surprise_sign(p.get("raw") or {}) for p in periods]
    nonzero = {v for v in signs if v}
    base = _base_name(item.get("en"))
    meaning = MEANING.get(base)
    inflation = meaning in (_CPI, ("근원물가 부담", "근원물가 둔화"),
                            ("생산자물가 부담", "생산자물가 둔화"),
                            ("근원 생산자물가 부담", "근원 생산자물가 둔화"),
                            ("PCE 물가 부담", "PCE 물가 둔화"),
                            ("근원 PCE 부담", "근원 PCE 둔화")) or base in (
        "Average Hourly Earnings MoM", "Average Hourly Earnings YoY",
        "Unit Labour Costs QoQ", "Michigan 1 Year Inflation Expectations")
    growth = meaning in (_JOBS, _CLAIMS, _MFG, _SVC, _HOUSING, _SENTIMENT, _RETAIL) or base in (
        "JOLTs Job Openings", "Personal Income MoM", "GDP Growth Rate QoQ",
        "Durable Goods Orders MoM", "Durable Goods Orders Ex Transp MoM",
        "Factory Orders MoM", "Industrial Production MoM", "S&P Global Composite PMI")
    if not nonzero:
        return ""
    if len(nonzero) > 1:
        if inflation:
            return "전월비와 전년비가 예상 대비 엇갈려 물가와 금리 전망에 미치는 영향을 한쪽 방향으로 판단하기는 어렵다."
        if growth:
            return "전월비와 전년비가 예상 대비 엇갈려 경기와 증시에 미치는 영향을 한쪽 방향으로 판단하기는 어렵다."
        return ""
    up = next(iter(nonzero)) > 0
    if base == "EIA Crude Oil Stocks Change":
        return ("원유재고 변화가 예상보다 높으면 공급 여유에 대한 기대가 커져 유가에 하락 압력을 줄 수 있다."
                if up else "원유재고 변화가 예상보다 낮으면 원유 수급이 예상보다 빠듯할 수 있다는 인식이 커져 유가에 상승 압력을 줄 수 있다.")
    if base in ("Fed Interest Rate Decision", "Interest Rate"):
        return ("예상보다 높은 기준금리는 기업의 자금 조달 비용과 할인율 부담을 높여 증시, 특히 성장주에 부정적인 영향을 줄 수 있다."
                if up else "예상보다 낮은 기준금리는 자금 조달 및 할인율 부담을 낮춰 증시에 긍정적으로 작용할 수 있다. 다만 경기 둔화 우려에 따라 반응은 달라질 수 있다.")
    if inflation:
        return ("예상보다 높은 물가 또는 비용 압력은 연준의 긴축 장기화 우려를 키워 성장주 투자심리에 부담을 줄 수 있다."
                if up else "예상보다 낮은 물가 또는 비용 압력은 금리 인상 부담을 완화해 성장주 투자심리에 긍정적으로 작용할 수 있다.")
    if growth:
        strong = not up if meaning == _CLAIMS else up
        if (meaning in (_MFG, _SVC) and "PMI" in base) or base == "S&P Global Composite PMI":
            try:
                value = float((item.get("raw") or {}).get("actual"))
            except (ValueError, TypeError):
                return ""
            if not math.isfinite(value):
                return ""
            level = "경기 확장 기준선인 50을 웃돌지만 " if value > 50 and not up else (
                "경기 위축 구간인 50 미만이지만 " if value < 50 and up else "")
            return (level + ("경기 활동이 예상보다 견조해 기업 실적 기대를 뒷받침할 수 있다."
                             if up else "경기 활동이 예상보다 약해 기업 실적에 대한 우려가 커질 수 있다.")
                    + " 다만 금리 전망에 따라 증시 반응은 달라질 수 있다.")
        return ("경기 또는 고용 여건이 예상보다 견조하다는 신호로 기업 실적 기대를 뒷받침할 수 있다. 다만 금리 인상 우려가 증시 상승을 제한할 수 있다."
                if strong else "경기 또는 고용 둔화 우려가 커져 기업 실적에 부담이 될 수 있다. 반면 금리 인하 기대가 높아질 가능성도 있다.")
    return ""


def release_news(item, now=None):
    """'미국 비농업 고용 12만, 예상(9만)보다 높았다' + a 발표·예상·이전 line."""
    now = now or dt.datetime.now(dt.timezone.utc)
    raw = item.get("raw") or {}
    actual = ko_number(raw.get("actual"), raw.get("scale"), raw.get("unit"))
    forecast = ko_number(raw.get("forecast"), raw.get("scale"), raw.get("unit"))
    previous = ko_number(raw.get("previous"), raw.get("scale"), raw.get("unit"))
    if actual is None:
        return None
    name = "미국 " + item["title"]
    # Put the complete actual / forecast / previous comparison in the flash headline.
    title = release_body(name, raw, actual, forecast, previous)
    short = re.sub(r"\s*\([^)]*\)", "", item["title"]).strip()
    try:
        a, f = float(raw.get("actual")), float(raw.get("forecast"))
        keyword = short + (" 예상 상회" if a > f else " 예상 하회" if a < f else " 예상 부합")
    except (TypeError, ValueError):
        keyword = short + " 발표"
    from backend import news_rules
    # Compact related-issue label: indicator name + forecast comparison only.
    # Never add interpretation (e.g. deficit expansion) or released figures.
    base = _base_name(item.get("en"))
    issue_name = {
        "Initial Jobless Claims": "신규 실업수당",
        "Continuing Jobless Claims": "계속 실업수당",
    }.get(base, re.sub(r"\s*\([^)]*\)", "", re.sub(r"\s*\((전월비|전년비)\)", r" \1", item["title"])).strip())
    # Only the approved related-issue names are shortened; preserve comparison period.
    issue_base, _, period = issue_name.rpartition(" ")
    if period not in ("전월비", "전년비"):
        issue_base, period = issue_name, ""
    issue_base = {
        "연준 기준금리 결정": "금리 결정",
        "시간당 평균임금": "평균임금",
        "경제활동참가율": "경제활동률",
        "JOLTs 구인건수": "JOLTs 구인",
        "소비자물가": "CPI",
        "생산자물가": "PPI",
        "PCE 물가": "PCE",
        "필라델피아 연은 제조업지수": "필라델피아 제조업",
        "뉴욕 엠파이어 제조업지수": "뉴욕 제조업",
        "댈러스 연은 제조업지수": "댈러스 제조업",
        "미시간대 소비자심리": "미시간 소비심리",
        "미시간대 1년 기대인플레이션": "1년 기대물가",
        "월간 재정수지": "재정수지",
        "2년물 국채 입찰": "2년물 입찰",
        "10년물 국채 입찰": "10년물 입찰",
        "30년물 국채 입찰": "30년물 입찰",
    }.get(issue_base, issue_base)
    issue_name = issue_base + (" " + period if period else "")
    try:
        a, f = float(raw.get("actual")), float(raw.get("forecast"))
        comparison = "예상 상회" if a > f else "예상 하회" if a < f else "예상 부합"
    except (TypeError, ValueError):
        try:
            a, p = float(raw.get("actual")), float(raw.get("previous"))
            comparison = "이전치 상회" if a > p else "이전치 하회" if a < p else "이전치 부합"
        except (TypeError, ValueError):
            comparison = "발표"
    issues = [issue_name + " " + comparison]
    from backend import news_rules
    import hashlib
    return {
        "id": hashlib.sha1(("econ:" + item["id"] + ":" + item["time"]).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": "지표", "title": title,
        "summary": "",
        "url": "", "published_at": now.isoformat(), "event_time": item["time"],
        "received_at": now.isoformat(), "updated_at": now.isoformat(),
        "tickers": [], "issues": issues[:3],
        "markets": RELEASE_MARKETS.get(_base_name(item.get("en"))) or news_rules.markets_for("지표", item.get("en", "")),
        "keyword": keyword, "indicator_intro": indicator_intro(item.get("en")),
        "market_impact": indicator_impact(item),
    }


def paired_release_news(item, now):
    """One article, one identity, both released readings; no extra API or AI."""
    periods = item["periods"]
    available = [(p, release_news(p, now)) for p in periods if p.get("actual") is not None]
    available = [(p,n) for p,n in available if n]
    if not available:
        return None
    first = dict(available[0][1])
    name = "미국 " + item["title"]
    sentences = []
    for i,(p,n) in enumerate(available):
        original = "미국 " + p["title"]
        target = (name + " " if i == 0 else "") + p["period"]
        title = n["title"]
        if title.startswith(original):
            title = target + title[len(original):]
        sentences.append(title)
    first["title"] = " ".join(sentences)
    tags = [n["issues"][0] for _,n in available if n.get("issues")]
    if len(tags)==2:
        a,b = tags
        if "전월비 " in a and "전년비 " in b:
            short, comparison = a.split("전월비 ",1)
            _, comparison2 = b.split("전년비 ",1)
            keyword = short + ("전월비·전년비 " + comparison if comparison==comparison2 else "전월비 " + comparison + "·전년비 " + comparison2)
        else:
            keyword = "·".join(tags)
    else:
        keyword = tags[0] if tags else item["title"]+" 발표"
    article_ids=[hashlib.sha1(("econ:"+p["id"]+":"+p["time"]).encode()).hexdigest()[:16] for p in periods]
    first.update(id=article_ids[0], event_time=item["time"], article_format="indicator_release_pair", event_ids=item["event_ids"],
                 member_article_ids=article_ids, keyword=keyword,issues=[keyword],
                 indicator_intro=indicator_intro(item.get("en")), market_impact=indicator_impact(item))
    return first

def paired_releases(items,existing,now):
    """Wait for both readings. If one remains missing, publish the available one after
    the existing 6-minute polling offset, then enrich the same article, never a new ID."""
    by_id={n.get("id"):n for n in (existing or []) if isinstance(n,dict)}
    out=[]
    for item in pair_economic_items(items):
        periods=item.get("periods")
        if not periods:continue
        when=_parse_datetime(item.get("time"))
        if when is None or not dt.timedelta(0)<=now-when<=NEWS_WINDOW:continue
        if any(p.get("actual") is None for p in periods) and now-when<dt.timedelta(minutes=6):continue
        news=paired_release_news(item,now)
        if not news:continue
        old=by_id.get(news["id"])
        if old and old.get("article_format")=="indicator_release_pair" and old.get("title")==news["title"]:continue
        out.append(news)
    return out

def attach_existing_indicator_intros(state, now, upload):
    """Enrich existing scheduled/released indicator articles, preserving text and time."""
    by_event={str(p["id"]):p for p in (state.get("items") or []) if isinstance(p,dict) and p.get("id")}
    by_release={hashlib.sha1(("econ:"+str(p["id"])+":"+str(p["time"])).encode()).hexdigest()[:16]:p
                for p in by_event.values() if p.get("time")}
    fresh=[]
    for row in state.get("news",[]) or []:
        if not isinstance(row,dict) or row.get("source")!="개미지티피" or row.get("category") not in ("지표","일정") or row.get("indicator_intro"):continue
        p=by_event.get(str(row.get("event_id") or "")) if row["category"]=="일정" else by_release.get(row.get("id"))
        if p and row.get("event_time")==p.get("time"):
            intro=indicator_intro(p.get("en"))
            if intro:fresh.append({**row,"indicator_intro":intro})
    if fresh:add_news(state,fresh,now,upload)
    return len(fresh)


EARNINGS_NEWS_WINDOW = dt.timedelta(hours=6)
# A stand-in clock (시간 미정, e.g. ORCL 12:00 UTC) can be many hours before the real release,
# so results for those rows may arrive up to a day after the stand-in time.
EARNINGS_TBD_NEWS_WINDOW = dt.timedelta(hours=24)
def _surprise(actual, forecast):
    """'7.6% 높았다' / '3.1% 낮았다' / '예상과 같았다', or None without both numbers."""
    try:
        a, f = float(actual), float(forecast)
    except (TypeError, ValueError):
        return None
    if a == f:
        return "예상과 같았다"
    if not f:
        return "높았다" if a > f else "낮았다"
    pct = ("%.1f" % (abs(a - f) / abs(f) * 100)).rstrip("0").rstrip(".")
    return "%s%% %s" % (pct, "높았다" if a > f else "낮았다")


def earnings_body(item):
    """Plain sentences for whichever actual values have arrived, then next-quarter forecasts."""
    name = item["title"]
    topic = _topic(name)
    when = {"after": "장 후 ", "before": "장 전 "}.get(item.get("session"), "")
    out = []
    actual, forecast = item.get("eps_actual"), item.get("eps_forecast")
    if actual is not None:
        eps_word = _surprise(actual, forecast)
        if eps_word == "예상과 같았다":
            out.append("%s %s실적에서 EPS %s달러로 예상과 같았다." % (topic, when, actual))
        elif eps_word:
            out.append("%s %s실적에서 EPS %s달러로 예상(%s달러)보다 %s." % (topic, when, actual, forecast, eps_word))
        else:
            out.append("%s %s실적에서 EPS %s달러를 발표했다." % (topic, when, actual))
    revenue = ko_number(item.get("revenue"), None, "$")
    revenue_forecast = ko_number(item.get("revenue_forecast"), None, "$")
    rev_word = _surprise(item.get("revenue"), item.get("revenue_forecast"))
    revenue_lead = "%s %s실적에서 " % (topic, when) if actual is None else ""
    if revenue and rev_word == "예상과 같았다":
        out.append("%s매출은 %s로 예상과 같았다." % (revenue_lead, revenue))
    elif revenue and rev_word:
        out.append("%s매출은 %s로 예상(%s)보다 %s." % (revenue_lead, revenue, revenue_forecast, rev_word))
    elif revenue:
        out.append("%s매출은 %s였다." % (revenue_lead, revenue))
    nxt_eps, nxt_rev = item.get("next_eps_forecast"), ko_number(item.get("next_revenue_forecast"), None, "$")
    parts = (["EPS %s달러" % nxt_eps] if nxt_eps else []) + (["매출 %s" % nxt_rev] if nxt_rev else [])
    if parts:
        day = item.get("next_date")
        lead = "다음 실적(%d월 %d일 예정) 예상은" % (int(day[5:7]), int(day[8:10])) if day else "다음 분기 예상은"
        out.append("%s %s다." % (lead, ", ".join(parts)))
    return " ".join(out)


def _earnings_outcome(actual, forecast):
    """Return a factual comparison label only when both actual and forecast exist."""
    try:
        actual_value, forecast_value = float(actual), float(forecast)
    except (TypeError, ValueError):
        return None
    return "상회" if actual_value > forecast_value else "하회" if actual_value < forecast_value else "부합"


def earnings_issue_tags(item):
    """Return one compact map/news keyword: EPS first, then revenue."""
    for field, forecast_field, label in (
        ("eps_actual", "eps_forecast", "EPS"),
        ("revenue", "revenue_forecast", "매출"),
    ):
        try:
            actual = float(item.get(field))
            forecast = float(item.get(forecast_field))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(actual) or not math.isfinite(forecast):
            continue
        if actual == forecast:
            return ["%s 예상치 부합" % label]
        outcome = "상회" if actual > forecast else "하회"
        if forecast != 0:
            surprise = abs(actual - forecast) / abs(forecast) * 100
            # Keep small but real differences visible instead of rounding them to 0.0%.
            precision = 2 if surprise < 0.1 else 1
            return ["%s 예상치 %.*f%% %s" % (label, precision, surprise, outcome)]
        return ["%s 예상치 %s" % (label, outcome)]
    return ["실적 발표"]


def earnings_impact(item):
    """Explain the comparison actually available; mixed EPS/revenue is not a single signal."""
    comparisons = []
    for actual, forecast, label in (("eps_actual", "eps_forecast", "주당순이익"),
                                    ("revenue", "revenue_forecast", "매출")):
        sign = _surprise_sign({"actual": item.get(actual), "forecast": item.get(forecast)})
        if sign:
            comparisons.append((label, sign))
    if not comparisons:
        return ""
    above = "·".join(label for label, sign in comparisons if sign > 0)
    below = "·".join(label for label, sign in comparisons if sign < 0)
    if above and below:
        return f"{above}은 예상치를 웃돌았지만 {below}은 예상치를 밑돌아 긍정·부정 요인이 엇갈린다. 향후 실적 전망에 따라 주가 반응은 달라질 수 있다."
    if above:
        return f"{above}의 예상치 상회는 실적 기대를 높여 주가에 긍정적인 영향을 줄 수 있다. 향후 분기 전망도 함께 살펴야 한다."
    return f"{below}의 예상치 하회는 실적 우려를 키워 주가에 부정적인 영향을 줄 수 있다. 향후 분기 전망도 함께 살펴야 한다."


def earnings_news(item, now=None):
    """Create one own-news item as EPS or revenue arrives; later values update the same article."""
    now = now or dt.datetime.now(dt.timezone.utc)
    actual, forecast = item.get("eps_actual"), item.get("eps_forecast")
    revenue_value = item.get("revenue")
    if actual is None and revenue_value is None:
        return None
    title = earnings_body(item)
    outcomes = [
        _earnings_outcome(actual, forecast) if actual is not None else None,
        _earnings_outcome(revenue_value, item.get("revenue_forecast")) if revenue_value is not None else None,
    ]
    primary = next((value for value in outcomes if value), None)
    keyword = ("실적 서프라이즈" if primary == "상회" else
               "실적 쇼크" if primary == "하회" else
               "실적 부합" if primary == "부합" else "실적 발표")
    import hashlib
    return {
        "id": hashlib.sha1(("earn:" + item["id"]).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": "실적", "title": title, "summary": "", "url": "",
        "published_at": now.isoformat(), "event_time": item["time"],
        "received_at": now.isoformat(), "updated_at": now.isoformat(),
        "tickers": [item.get("ticker")] if item.get("ticker") else [],
        "issues": earnings_issue_tags(item), "markets": [], "keyword": keyword,
        "market_impact": earnings_impact(item),
    }


def new_earnings(previous, current, now):
    """Return an earnings event when any reported actual value first arrives or changes."""
    before = {i.get("id"): (i.get("eps_actual"), i.get("revenue")) for i in previous or []}
    out = []
    for item in current:
        old_eps, old_revenue = before.get(item.get("id"), (None, None))
        eps_changed = item.get("eps_actual") is not None and item.get("eps_actual") != old_eps
        revenue_changed = item.get("revenue") is not None and item.get("revenue") != old_revenue
        if not (eps_changed or revenue_changed):
            continue
        if _earnings_news_window_open(item, now):
            out.append(item)
    return out


def _earnings_news_window_open(item, now):
    """True while reported values for this row may still become news (longer for 시간 미정)."""
    try:
        when = dt.datetime.fromisoformat(item["time"].replace("Z", "+00:00"))
    except (TypeError, ValueError, KeyError, AttributeError):
        return False
    limit = EARNINGS_TBD_NEWS_WINDOW if item.get("time_tbd") is True else EARNINGS_NEWS_WINDOW
    return dt.timedelta(0) <= now - when <= limit


def missing_earnings_news(earnings, news, now):
    """Reported rows inside their news window that have no article yet (no API call).

    A full refresh can bring actuals after the event-relative polls ended; this makes sure
    such rows still get their article on the next minute tick instead of never.
    """
    have = {row.get("id") for row in news or [] if isinstance(row, dict)}
    out = []
    for item in earnings or []:
        if item.get("eps_actual") is None and item.get("revenue") is None:
            continue
        if not _earnings_news_window_open(item, now):
            continue
        article = earnings_news(item, now)
        if article and article["id"] not in have:
            out.append(article)
    return out


def revised_earnings_news(earnings, news, now):
    """Existing 실적 articles whose numbers TradingView changed later (no API call).

    ACN 2026-12-17: the article said EPS 4.02 while the schedule later showed 4.06, because
    changes were only turned into news within the 6-hour window. An article that still exists
    is rewritten with the current numbers; its publication time stays the same (add_news).
    """
    have = {row.get("id"): row for row in news or [] if isinstance(row, dict) and row.get("id")}
    out = []
    for item in earnings or []:
        if item.get("eps_actual") is None and item.get("revenue") is None:
            continue
        article = earnings_news(item, now)
        old = have.get(article["id"]) if article else None
        if old is None:
            continue
        if (old.get("title"), old.get("issues"), old.get("keyword")) != (
                article["title"], article["issues"], article["keyword"]):
            out.append(article)
    return out


def analyst_top100_symbols(path=None):
    """Fixed production universe; explicit path is retained for historical fixture tests."""
    if path is None:
        from backend.us_stock_news_scope import US_NEWS_SYMBOLS
        return US_NEWS_SYMBOLS
    try:
        data = json.loads(Path(path or ANALYST_TOP100_PATH).read_text(encoding="utf-8"))
        if (data.get("source"), data.get("market"), data.get("rank_type")) != ("kiwoom", "US", "trading_value"):
            return None
        rows = data["items"]
        if not isinstance(rows, list) or len(rows) != 100:
            return None
        if sorted(row["rank"] for row in rows) != list(range(1, 101)):
            return None
        symbols = {str(row["symbol"]).strip().upper() for row in rows}
        if len(symbols) != 100 or not all(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol) for symbol in symbols):
            return None
        return symbols
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def analyst_in_top100(item, symbols):
    tickers = item.get("tickers")
    from backend.us_stock_news_scope import canonical_news_symbol
    return isinstance(tickers, list) and bool(tickers) and all(canonical_news_symbol(t) in symbols for t in tickers)


def prune_analyst_news(state, symbols, now, upload):
    """Remove out-of-ranking analyst rows only, preserving every other row verbatim."""
    if symbols is None or not isinstance(state.get("news"), list):
        return 0
    existing = state["news"]
    kept = [row for row in existing if not isinstance(row, dict)
            or row.get("category") != "투자의견" or analyst_in_top100(row, symbols)]
    removed = len(existing) - len(kept)
    if removed:
        upload({"ok": True, "generated_at": now.isoformat(), "items": kept}, NEWS_KEY)
        state["news"] = kept
    return removed


def add_news(state, fresh, now, upload):
    """Upsert by stable ID; publication time never changes when an article is enriched."""
    existing = state.get("news") if isinstance(state.get("news"), list) else []
    by_id = {n.get("id"): n for n in existing if isinstance(n, dict) and n.get("id")}
    for item in fresh:
        key = item.get("id")
        if not key:
            continue
        # Grouped indicators replace only the exact same release's individual rows.
        # Keep the monthly article identity and earliest original publication time.
        if item.get("article_format") in ("indicator_release_pair","indicator_schedule_pair"):
            member_ids=set(item.get("member_article_ids") or [])
            related=[n for k,n in by_id.items() if k in member_ids and n.get("event_time")==item.get("event_time")
                     and n.get("source")=="개미지티피" and n.get("category")==item.get("category")]
            if related:
                earliest=min(related,key=lambda n:n.get("published_at") or now.isoformat())
                item={**item,"published_at":earliest.get("published_at"),"received_at":earliest.get("received_at")}
                for n in related:
                    if n.get("id")!=key:by_id.pop(n["id"],None)
        old = by_id.get(key)
        if old:
            merged = dict(old)
            merged.update(item)
            # Old releases used the scheduled event time as published_at. If a later
            # enrichment proves this is one of those legacy rows, correct it to the
            # first observed/published time available now; otherwise preserve it.
            legacy_planned_time = False
            if not old.get("received_at") and not old.get("event_time") and item.get("event_time"):
                try:
                    old_time = dt.datetime.fromisoformat(str(old.get("published_at", "")).replace("Z", "+00:00"))
                    event_time = dt.datetime.fromisoformat(str(item["event_time"]).replace("Z", "+00:00"))
                    legacy_planned_time = old_time == event_time
                except (TypeError, ValueError):
                    pass
            if legacy_planned_time:
                merged["published_at"] = item.get("published_at") or now.isoformat()
                merged["received_at"] = item.get("received_at") or now.isoformat()
            else:
                merged["published_at"] = old.get("published_at") or item.get("published_at") or now.isoformat()
                merged["received_at"] = old.get("received_at") or item.get("received_at") or now.isoformat()
            merged["updated_at"] = item.get("updated_at") or now.isoformat()
            by_id[key] = merged
        else:
            created = dict(item)
            created.setdefault("published_at", now.isoformat())
            created.setdefault("received_at", created["published_at"])
            created.setdefault("updated_at", created["published_at"])
            by_id[key] = created

    def published_stamp(item):
        try:
            return dt.datetime.fromisoformat(str(item.get("published_at", "")).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError, OSError):
            return 0

    ordered = sorted((n for n in by_id.values() if published_stamp(n) >= (now - OTHER_NEWS_DAYS).timestamp()), key=published_stamp, reverse=True)
    analyst = [n for n in ordered if n.get("category") == "투자의견"][:ANALYST_KEEP]
    cutoff = (now - OTHER_NEWS_DAYS).timestamp()
    # All published news formats have the same 24-hour retention.
    fed_cutoff = (now - FED_OWN_NEWS_KEEP_DAYS).timestamp()
    fed_own = [n for n in ordered
               if n.get("article_format") == "fed_two_sentence_summary"
               and published_stamp(n) >= fed_cutoff]
    option_flow = [n for n in ordered
                   if n.get("category") != "투자의견" and n.get("article_format") == "option_flow"][:OPTION_FLOW_KEEP]
    others = [n for n in ordered
              if n.get("category") != "투자의견"
              and n.get("article_format") not in ("fed_two_sentence_summary", "option_flow")
              and published_stamp(n) >= cutoff][:NEWS_KEEP]
    news = sorted(analyst + fed_own + option_flow + others, key=published_stamp, reverse=True)
    upload({"ok": True, "generated_at": now.isoformat(), "items": news}, NEWS_KEY)
    state["news"] = news
    return len(fresh)


# Owner 2026-12-18: 일정 news comes out once a day at 07:10 KST (the 마감시황 time), all at once,
# for every release from then until 07:10 the next day, instead of one hour before each release.
# A release found later in the day, or a run that missed 07:10, is issued on the next run.
SCHEDULE_NEWS_ISSUE_AT = dt.time(7, 10)


def _schedule_news_window(now):
    """(start, end) of the 24 hours that the 07:10 KST 일정 news covers at `now`."""
    local = now.astimezone(KST)
    start = dt.datetime.combine(local.date(), SCHEDULE_NEWS_ISSUE_AT, tzinfo=KST)
    if local < start:
        start -= dt.timedelta(days=1)
    return start, start + dt.timedelta(days=1)


def _schedule_day_word(release, now):
    """'오늘' or '내일' for a release, counted in Korean dates from when the news is published."""
    days = (release.astimezone(KST).date() - now.astimezone(KST).date()).days
    return {0: "오늘", 1: "내일"}.get(days, "%d월 %d일" % (release.astimezone(KST).month, release.astimezone(KST).day))


def _final_consonant(text):
    """Whether the last sound of text, read aloud, ends in a consonant: 'PMI' (피엠아이) no, '고용' yes,
    'GDP' no, 'ISM' (엠) yes, '7만' yes, '4.4%' (퍼센트) no."""
    last = re.sub(r"[\s)\]'\"]+$", "", text or "")[-1:]
    if "가" <= last <= "힣":
        return (ord(last) - 0xAC00) % 28 != 0
    if last.isdigit():
        return last in "0136789"
    return last.upper() in "LMNR" and last != ""


def _topic(name):
    return name + ("은" if _final_consonant(name) else "는")


def _copula_end(text):
    """'이전 7만' -> '이전 7만이다', '예상 52.1' -> '예상 52.1이다', '0.36달러' -> '0.36달러다' (as read aloud)."""
    return text + ("이다" if _final_consonant(text) else "다")


def _is_fed_schedule(item):
    return item.get("kind") == "fed_event" and item.get("event_type") in {
        "fomc_minutes", "fomc_press_conference", "speech", "testimony"}


def _schedule_news_items(state):
    """Preserve existing economic/earnings reminders and include official Fed events."""
    raw = state.get("items") or []
    events = [event for event in state.get("fed_events") or [] if _is_fed_schedule(event)]
    # Reuse the already tested same-time official/TradingView duplicate filter.
    canonical_ids = {item["id"] for item in combine_schedule_items(raw, [], [], events)}
    economic = [item for item in pair_economic_items(raw) if item.get("id") in canonical_ids]
    return economic + (state.get("earnings") or []) + events


def _fed_schedule_copy(item, day, clock):
    event_type = item["event_type"]
    if event_type == "fomc_minutes":
        return ("미국 연방준비제도는 %s %s(한국시간)에 FOMC 의사록을 공개할 예정이다." % (day, clock),
                "FOMC 의사록 발표 예정")
    if event_type == "fomc_press_conference":
        return ("미국 연방준비제도는 %s %s(한국시간)에 FOMC 기자회견을 열 예정이다." % (day, clock),
                "FOMC 기자회견 예정")
    speaker = str(item.get("speaker") or "").strip()
    subject = (speaker + " 연준 위원") if speaker else "연준"
    if event_type == "testimony":
        action, label = "의회에서 증언할", "의회 증언"
    elif "대담" in str(item.get("title") or ""):
        action, label = "대담에 참석할", "대담"
    elif "개회사" in str(item.get("title") or ""):
        action, label = "개회사를 할", "개회사"
    else:
        action, label = "연설할", "연설"
    return ("%s %s %s(한국시간)에 %s 예정이다." % (_topic(subject), day, clock, action),
            (speaker + " " if speaker else "연준 ") + label + " 예정")


def _same_fed_reminder(row, item, when):
    if (row.get("category") != "일정" or _parse_datetime(row.get("event_time")) != when):
        return False
    text = str(row.get("title") or "") + " " + str(row.get("keyword") or "")
    if item["event_type"] == "fomc_minutes":
        return bool(re.search(r"(?:FOMC|연준)\s*(?:의사록|회의록)", text, re.I))
    if item["event_type"] == "fomc_press_conference":
        return bool(re.search(r"(?:FOMC|연준)\s*기자회견", text, re.I))
    speaker = str(item.get("speaker") or "")
    action = r"증언" if item["event_type"] == "testimony" else r"연설|발언|대담|개회사"
    return bool(speaker and speaker in text and re.search(action, text))


def upcoming_news(state, now):
    """일정 news from 07:10 KST to 07:10 the next day, including official Fed events."""
    import hashlib
    reminded = state.get("reminded") if isinstance(state.get("reminded"), list) else []
    done = set(reminded)
    out = []
    window_start, window_end = _schedule_news_window(now)
    for item in _schedule_news_items(state):
        key = item.get("id")
        periods=item.get("periods")
        remind_key=("pair:"+":".join(item["event_ids"])) if periods else key
        try:
            when = dt.datetime.fromisoformat(str(item.get("time")).replace("Z", "+00:00"))
        except ValueError:
            continue
        # A 시간 미정 row's clock is a stand-in: go by the start of its usual release hours.
        tbd_window = _tbd_poll_window(item)
        release = tbd_window[0] if tbd_window else when
        if not key or remind_key in done or not (window_start <= release < window_end and release > now):
            continue
        day = _schedule_day_word(release, now)
        local = when.astimezone(KST)
        clock = "%d시" % local.hour + (" %d분" % local.minute if local.minute else "")
        if _is_fed_schedule(item):
            # A TradingView reminder already published before official refresh stays as-is.
            if any(_same_fed_reminder(row, item, when)
                   for row in state.get("news") or [] if isinstance(row, dict)):
                continue
            body, keyword = _fed_schedule_copy(item, day, clock)
            tickers, issues, markets = [], [], []
        elif item.get("kind") == "earnings":
            if item.get("eps_actual") is not None:
                continue
            name = item["title"]
            session = {"after": "장 후 ", "before": "장 전 "}.get(item.get("session"), "")
            if item.get("time_tbd"):
                # TradingView's clock is a stand-in: say only the session, never that clock.
                when_text = {"after": "미국 장 마감 후(한국시간 %s 새벽) " % day,
                             "before": "미국 장 시작 전(한국시간 %s 밤) " % day}.get(item.get("session"), "")
                if when_text:
                    body = "%s %s실적을 발표할 예정이다." % (_topic(name), when_text)
                else:
                    body = "%s %s 실적을 발표할 예정이다. 정확한 발표 시간은 아직 알려지지 않았다." % (_topic(name), day)
            else:
                body = "%s %s %s(한국시간) %s실적을 발표할 예정이다." % (_topic(name), day, clock, session)
            facts = (["EPS 예상은 %s달러" % item["eps_forecast"]] if item.get("eps_forecast") else [])
            revenue_forecast = ko_number(item.get("revenue_forecast"), None, "$")
            facts += ["매출 예상은 %s" % revenue_forecast] if revenue_forecast else []
            if facts:
                body += " " + _copula_end(", ".join(facts)) + "."
            tickers = [item["ticker"]] if item.get("ticker") else []
            issues, markets, keyword = [], [], "실적 발표 예정"
        else:
            if item.get("actual") is not None:
                continue
            name = "미국 " + item["title"] + (" 전월비와 전년비" if periods else "")
            body = "%s %s %s(한국시간)에 발표된다." % (_topic(name), day, clock)
            rate_decision = str(item.get("en") or "").strip().casefold() == "interest rate"
            if rate_decision:
                body = "미국 연방준비제도는 %s %s(한국시간)에 FOMC 기준금리 결정을 발표할 예정이다." % (day, clock)
            raw = item.get("raw") or {}
            facts = [("예상", ko_number(raw.get("forecast"), raw.get("scale"), raw.get("unit")) or item.get("forecast")),
                     ("이전", ko_number(raw.get("previous"), raw.get("scale"), raw.get("unit")) or item.get("previous"))]
            facts = ["%s %s" % (k, v) for k, v in facts if v]
            if periods:
                block=[]
                for reading in periods:
                    raw=reading.get("raw") or {}
                    values=[("예상",ko_number(raw.get("forecast"),raw.get("scale"),raw.get("unit")) or reading.get("forecast")),("이전",ko_number(raw.get("previous"),raw.get("scale"),raw.get("unit")) or reading.get("previous"))]
                    words=["%s %s"%(k,v) for k,v in values if v]
                    if words:block.append(reading["period"]+"는 "+_copula_end(", ".join(words))+".")
                if block:body+=" "+" ".join(block)
            elif facts:
                body += " " + _copula_end(", ".join(facts)) + "."
            from backend import news_rules
            tickers = []
            issues = []
            markets = news_rules.markets_for("지표", item.get("en", ""))
            keyword = "FOMC 기준금리 결정 예정" if rate_decision else re.sub(r"\s*\([^)]*\)", "", item["title"]).strip() + " 발표 예정"
        issues = (["발표 시간 미정"] if item.get("time_tbd")
                  else ["%02d:%02d 발표 예정" % (local.hour, local.minute)])    # Korean time; same time groups together
        done.add(remind_key)
        reminded.append(remind_key)
        if periods:
            done.update(item["event_ids"])
            reminded.extend(k for k in item["event_ids"] if k not in reminded)
        out.append({"id": hashlib.sha1(("soon:" + key + ":" + item["time"]).encode()).hexdigest()[:16],
                    "source": "개미지티피", "category": "일정", "title": body, "summary": "", "url": "",
                    "published_at": now.isoformat(), "event_time": item["time"], "event_id": key,
                    "received_at": now.isoformat(), "updated_at": now.isoformat(),
                    "tickers": tickers, "issues": issues, "markets": markets, "keyword": keyword,
                    **({"indicator_intro":indicator_intro(item.get("en"))} if item.get("kind")!="earnings" and not _is_fed_schedule(item) else {}),
                    **({"article_format":"indicator_schedule_pair","event_ids":item["event_ids"],
                        "member_article_ids":[hashlib.sha1(("soon:"+p["id"]+":"+p["time"]).encode()).hexdigest()[:16] for p in periods]} if periods else {})})
    state["reminded"] = reminded[-500:]
    return out


# Owner 2026-12-18: a 일정 row goes away once its result is in, instead of staying 24 hours.
# Without a result it goes when the server stops checking: 3 hours after the release (the last
# poll offset), or, for a 시간 미정 earnings row, at the end of that day's release-hours window.
SCHEDULE_NEWS_KEEP_AFTER = dt.timedelta(minutes=max(POLL_OFFSETS_MINUTES[-1], EARNINGS_POLL_OFFSETS_MINUTES[-1]))


def _schedule_has_result(item):
    if item.get("kind") == "earnings":
        return item.get("eps_actual") is not None
    return item.get("actual") is not None


def _schedule_news_deadline(item, event_time):
    """UTC time after which an unreported 일정 row is removed."""
    window_ = _tbd_poll_window(item) if item else None
    if window_:
        return window_[1]
    when = _parse_datetime(item.get("time")) if item else None
    when = when or _parse_datetime(event_time)
    # The official event has no actual/forecast value to await.
    if item and _is_fed_schedule(item):
        return when
    return when + SCHEDULE_NEWS_KEEP_AFTER if when else None


def remove_option_flow_news(state, now, upload):
    """Remove every 큰 옵션 거래 row (article_format option_flow). Every other row is kept verbatim."""
    if not isinstance(state.get("news"), list):
        return 0
    existing = state["news"]
    kept = [row for row in existing if not (isinstance(row, dict) and row.get("article_format") == "option_flow")]
    removed = len(existing) - len(kept)
    if removed:
        upload({"ok": True, "generated_at": now.isoformat(), "items": kept}, NEWS_KEY)
        state["news"] = kept
    return removed


def prune_schedule_news(state, now, upload):
    """Remove own 일정 rows (upcoming_news) whose release has a result or is past its deadline.

    Every other row is kept verbatim. A row is matched to its schedule entry by event_id, or by
    the same ID upcoming_news gives it (rows written before event_id existed).
    """
    import hashlib
    if not isinstance(state.get("news"), list):
        return 0
    schedule = {}
    for item in _schedule_news_items(state):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        schedule.setdefault("event:" + str(item["id"]), item)
        if item.get("time"):
            soon_id = hashlib.sha1(("soon:" + str(item["id"]) + ":" + str(item["time"])).encode()).hexdigest()[:16]
            schedule.setdefault("row:" + soon_id, item)
    existing = state["news"]
    kept = []
    for row in existing:
        if (not isinstance(row, dict) or row.get("source") != "개미지티피" or row.get("category") != "일정"
                or not row.get("event_time")):
            kept.append(row)
            continue
        item = schedule.get("event:" + str(row.get("event_id") or "")) or schedule.get("row:" + str(row.get("id")))
        if item and _schedule_has_result(item):
            continue
        if item and item.get("periods") and any(n.get("article_format")=="indicator_release_pair" and n.get("event_time")==row.get("event_time") and n.get("event_ids")==item.get("event_ids") for n in existing if isinstance(n,dict)):
            continue
        if item is None and "발표 시간 미정" in (row.get("issues") or []):
            kept.append(row)      # stand-in clock only; the 24-hour retention still applies
            continue
        deadline = _schedule_news_deadline(item, row.get("event_time"))
        if deadline is not None and now >= deadline:
            continue
        kept.append(row)
    removed = len(existing) - len(kept)
    if removed:
        upload({"ok": True, "generated_at": now.isoformat(), "items": kept}, NEWS_KEY)
        state["news"] = kept
    return removed


def new_releases(previous_items, items, now):
    """Items whose actual value just arrived (it was empty, or the item is new) within NEWS_WINDOW."""
    before = {i.get("id"): i.get("actual") for i in previous_items or []}
    out = []
    for item in items:
        if item.get("actual") is None or before.get(item["id"]) is not None:
            continue
        when = dt.datetime.fromisoformat(item["time"].replace("Z", "+00:00"))
        if dt.timedelta(0) <= now - when <= NEWS_WINDOW:
            out.append(item)
    return out


def _parse_datetime(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _needs_economic_actual(item):
    return item.get("actual") is None


def _needs_earnings_actual(item):
    return (item.get("eps_actual") is None or
            (item.get("revenue_forecast") is not None and item.get("revenue") is None))


def _active_poll_items(items, now, needs_actual):
    active = []
    for item in items or []:
        when = _parse_datetime(item.get("time"))
        if not item.get("id") or when is None or not needs_actual(item):
            continue
        age = now - when
        if -dt.timedelta(minutes=1) <= age <= POLL_MAX_AGE:
            active.append(item)
    return active


def _earnings_poll_offsets(item):
    return EARNINGS_POLL_OFFSETS_MINUTES


def _needs_timed_earnings_actual(item):
    """Event-relative polling is only for earnings with a known release time."""
    return item.get("time_tbd") is not True and _needs_earnings_actual(item)


def _tbd_poll_window(item):
    """(start, end) UTC of the usual release hours on a 시간 미정 row's New York date, else None."""
    hours = EARNINGS_TBD_POLL_WINDOWS.get(item.get("session"))
    when = _parse_datetime(item.get("time"))
    if item.get("time_tbd") is not True or not hours or when is None:
        return None
    day = when.astimezone(FED_TIMEZONE).date()
    (sh, sm), (eh, em) = hours
    start = dt.datetime(day.year, day.month, day.day, sh, sm, tzinfo=FED_TIMEZONE)
    end = dt.datetime(day.year, day.month, day.day, eh, em, tzinfo=FED_TIMEZONE)
    return start.astimezone(dt.timezone.utc), end.astimezone(dt.timezone.utc)


def _tbd_poll_active(items, now):
    active = []
    for item in items or []:
        window_ = _tbd_poll_window(item)
        if item.get("id") and window_ and window_[0] <= now <= window_[1] and _needs_earnings_actual(item):
            active.append(item)
    return active


def tbd_poll_due_items(items, tbd_poll, now, requests):
    """시간 미정 rows inside their release hours whose last check is 10+ minutes old."""
    if requests >= DAILY_REQUESTS - EARNINGS_TBD_POLL_RESERVE:
        return []
    due = []
    for item in _tbd_poll_active(items, now):
        last = _parse_datetime(tbd_poll.get(item["id"])) if isinstance(tbd_poll, dict) else None
        # The timer ticks about every 64s; allow a little slack so a check is not pushed to 11 minutes.
        if last is None or now - last >= EARNINGS_TBD_POLL_EVERY - dt.timedelta(seconds=40):
            due.append(item)
    return due


def mark_tbd_poll(tbd_poll, items, now):
    for item in items or []:
        if item.get("id") and item.get("time_tbd") is True:
            tbd_poll[item["id"]] = now.isoformat()


def prune_tbd_poll(tbd_poll, items, now):
    active = {item["id"] for item in _tbd_poll_active(items, now)}
    for key in list(tbd_poll):
        if key not in active:
            tbd_poll.pop(key, None)


def poll_due_items(items, poll_state, now, needs_actual, offsets_for=None):
    """Events whose next event-relative TradingView poll time has arrived."""
    due = []
    for item in _active_poll_items(items, now, needs_actual):
        key = item["id"]
        record = poll_state.get(key) if isinstance(poll_state, dict) else None
        if not isinstance(record, dict):
            record = None
        if record and record.get("time") != item.get("time"):
            record = None
        if not record:
            due.append(item)
            continue
        retry_at = _parse_datetime(record.get("retry_at"))
        if retry_at is not None:
            if now >= retry_at:
                due.append(item)
            continue
        try:
            index = int(record.get("next_index", 0))
        except (TypeError, ValueError):
            index = 0
        offsets = offsets_for(item) if offsets_for else POLL_OFFSETS_MINUTES
        if index >= len(offsets):
            continue
        when = _parse_datetime(item["time"])
        target = when + dt.timedelta(minutes=offsets[index])
        if now >= target:
            due.append(item)
    return due


def mark_poll_attempt(poll_state, items, now, offsets_for=None):
    """Advance each event to the next future offset, skipping missed polls after downtime."""
    for item in items or []:
        when = _parse_datetime(item.get("time"))
        key = item.get("id")
        if when is None or not key:
            continue
        offsets = offsets_for(item) if offsets_for else POLL_OFFSETS_MINUTES
        next_index = len(offsets)
        for index, offset in enumerate(offsets):
            if when + dt.timedelta(minutes=offset) > now:
                next_index = index
                break
        poll_state[key] = {"time": item["time"], "next_index": next_index, "last_at": now.isoformat()}


def mark_poll_failure(poll_state, items, now):
    """Retry a failed due-event API call on the next minute tick, not at the next long offset."""
    retry_at = (now + dt.timedelta(minutes=1)).isoformat()
    for item in items or []:
        record = poll_state.get(item.get("id"))
        if isinstance(record, dict) and record.get("time") == item.get("time"):
            record["retry_at"] = retry_at


def prune_poll_state(poll_state, items, now, needs_actual):
    active = {item["id"]: item["time"] for item in _active_poll_items(items, now, needs_actual)}
    for key, record in list(poll_state.items()):
        if key not in active or not isinstance(record, dict) or record.get("time") != active[key]:
            poll_state.pop(key, None)


def refresh_due(state, success_key, attempt_key, now):
    """Hourly full refresh with a five-minute retry after an API failure."""
    success = _parse_datetime(state.get(success_key))
    if success is not None and now - success < HOURLY:
        return False
    attempted = _parse_datetime(state.get(attempt_key))
    if attempted is not None and now - attempted < REFRESH_RETRY:
        return False
    return True


def consume_request(state):
    if int(state.get("requests", 0) or 0) >= DAILY_REQUESTS:
        return False
    state["requests"] = int(state.get("requests", 0) or 0) + 1
    return True


def fetch_fed_weekly(*, opener=urllib.request.urlopen):
    request = urllib.request.Request(FED_WEEKLY_URL, headers={"User-Agent": "gaemiGTP-calendar/1.0"})
    with opener(request, timeout=10) as response:
        rows = json.load(response)
    if not isinstance(rows, list) or not any(
        isinstance(row, dict) and row.get("country") and row.get("date") for row in rows
    ):
        raise RuntimeError("fed_weekly_unexpected_response")
    return rows


def build_fed_weekly_events(rows, now):
    start, end = window(now)
    events = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("country") != "USD":
            continue
        raw_title = str(row.get("title") or "")
        match = FED_WEEKLY_TITLE.fullmatch(raw_title.strip())
        when = _parse_datetime(row.get("date"))
        if not match or when is None or when.tzinfo is None or not start <= when.timestamp() <= end:
            continue
        name, action = match.groups()
        surname = name.split()[-1].casefold()
        speaker = next((value for english, value in FED_SPEAKER_NAMES.items()
                        if english.split()[-1].casefold() == surname), name)
        event_type = "testimony" if action.casefold() == "testifies" else "speech"
        label = "의회 증언" if event_type == "testimony" else "발언"
        time = when.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        identity = f"{event_type}|{surname}|{time}"
        event_id = "fed:weekly:" + hashlib.sha1(identity.encode("utf-8")).hexdigest()[:20]
        events[event_id] = {
            "id": event_id, "kind": "fed_event", "event_type": event_type,
            "time": time, "title": f"연준 {label} · {speaker}", "speaker": speaker,
            "detail": "", "source": "Forex Factory", "importance": 3,
        }
    return sorted(events.values(), key=lambda event: (event["time"], event["id"]))


def fetch_trump_calendar(now, *, opener=urllib.request.urlopen):
    start, end = window(now)
    months = sorted({(day.year, day.month) for day in (
        dt.datetime.fromtimestamp(start, FED_TIMEZONE),
        now.astimezone(FED_TIMEZONE),
        dt.datetime.fromtimestamp(end, FED_TIMEZONE),
    )})
    def fetch_month(year, month):
        url = TRUMP_CALENDAR_URL.format(year=year, month=FED_MONTH_NAMES[month - 1])
        with opener(url, timeout=10) as response:
            data = json.load(response)
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise RuntimeError("trump_calendar_unexpected_response")
        return data

    current = now.astimezone(FED_TIMEZONE)
    data = fetch_month(current.year, current.month)
    rows = data["data"]
    metadata = data.get("meta") or {}
    linked_months = {metadata.get("last_month"), metadata.get("next_month")}
    for year, month in months:
        name = f"{FED_MONTH_NAMES[month - 1]}-{year}"
        if name in linked_months or f"{name}.json" in linked_months:
            rows.extend(fetch_month(year, month)["data"])
    return rows


def build_trump_events(rows, now):
    start, end = window(now)
    events = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("type") != "President Schedule":
            continue
        details = re.sub(r"\s+", " ", str(row.get("details") or "")).strip()
        coverage = str(row.get("coverage") or "").casefold()
        if "closed press" in coverage or not re.search(
            r"open press|on camera|credentialed media|\bpool\b", coverage,
        ):
            continue
        if not re.match(r"^the president\b", details, re.I) or re.search(
            r"\b(?:departs|arrives|travels|motorcade|pool call|executive time|photo opportunity)\b",
            details, re.I,
        ):
            continue
        date, time = row.get("date"), row.get("time")
        if not isinstance(date, str) or not isinstance(time, str):
            continue
        try:
            local = dt.datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=FED_TIMEZONE)
        except ValueError:
            continue
        if not start <= local.timestamp() <= end:
            continue
        if re.search(r"\b(?:press conference|press briefing|news conference)\b", details, re.I):
            label = "기자회견"
        elif re.search(r"\b(?:remarks|speech|address)\b", details, re.I):
            label = "공개 연설"
        elif re.search(r"\b(?:meeting|meets)\b", details, re.I):
            label = "공개 회담"
        elif re.search(r"\b(?:signs|signing)\b", details, re.I):
            label = "공개 서명"
        elif "army-navy football game" in details.casefold():
            label = "육군·해군 풋볼 경기 참석"
        else:
            label = "공개 행사"
        utc = local.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        identity = f"{utc}|{details.casefold()}"
        event_id = "trump:" + hashlib.sha1(identity.encode("utf-8")).hexdigest()[:20]
        location = str(row.get("location") or "").strip()
        events[event_id] = {
            "id": event_id, "kind": "president_event", "time": utc,
            "title": f"트럼프 {label}", "detail": " · ".join(filter(None, (details, location))),
            "source": "Roll Call",
        }
    return sorted(events.values(), key=lambda event: (event["time"], event["id"]))


def combine_schedule_items(items, earnings, corp, fed_events):
    """Merge all schedule sources and suppress only same-time Fed events already in TradingView."""
    def duplicate_of_fed(item):
        title = str(item.get("title") or "")
        if item.get("kind") in {"earnings", "dividend", "ipo", "fed_event"}:
            return False
        when = _parse_datetime(item.get("time"))
        if when is None:
            return False
        for event in fed_events or []:
            event_when = _parse_datetime(event.get("time"))
            if event_when is None or abs((when - event_when).total_seconds()) > 30 * 60:
                continue
            if event.get("event_type") == "fomc_press_conference" and title == "연준 기자회견":
                return True
            if when == event_when and event.get("event_type") == "fomc_minutes":
                if (title in {"FOMC 의사록", "FOMC 회의록", "연준 의사록", "연준 회의록"}
                        or re.fullmatch(r"FOMC\s+Minutes", str(item.get("en") or title), re.I)):
                    return True
            if when == event_when and event.get("event_type") == "speech":
                raw = str(item.get("en") or "")
                speaker = str(event.get("speaker") or "")
                if re.search(r"\b(?:speech|speaks|remarks|interview)\b", raw, re.I):
                    if any(korean == speaker and re.search(r"\b" + re.escape(english.split()[-1]) + r"\b", raw, re.I)
                           for english, korean in FED_SPEAKER_NAMES.items()):
                        return True
            if (event.get("event_type") == "speech" and title == "파월 의장 연설"
                    and event.get("speaker") == "제롬 파월"):
                return True
        return False

    merged = [item for item in pair_economic_items(items) if not duplicate_of_fed(item)]
    merged.extend(earnings or [])
    merged.extend(corp or [])
    merged.extend(fed_events or [])
    out, seen = [], set()
    for item in merged:
        key = item.get("id")
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        out.append(item)
    return sorted(out, key=lambda item: item.get("time") or "")


def merge_earnings(previous, updates, symbols=None):
    """Replace only the requested tickers during targeted polling; full refresh replaces all."""
    if not symbols:
        return sorted(updates, key=lambda item: item["time"])
    tickers = {str(symbol).rsplit(":", 1)[-1] for symbol in symbols}
    merged = {item.get("id"): item for item in previous or [] if item.get("id") and item.get("ticker") not in tickers}
    for item in updates:
        if item.get("id"):
            merged[item["id"]] = item
    return sorted(merged.values(), key=lambda item: item["time"])


def chunks(values, size):
    for index in range(0, len(values), size):
        yield values[index:index + size]


def read_state(path=STATE_PATH):
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".econcal-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.replace(tmp, path)


def run(now=None, *, fetcher=fetch, upload=None, translate_names=None, state_path=STATE_PATH,
        earnings_fetcher=fetch_earnings, analyst_fetcher=None, analyst_top100_path=None,
        fed_calendar_fetcher=fetch_fed_calendar, fed_weekly_fetcher=None, trump_calendar_fetcher=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    day = now.astimezone(KST).date().isoformat()
    if state.get("day") != day:
        state["day"], state["requests"] = day, 0
    state["requests"] = int(state.get("requests", 0) or 0)
    # Preserve the previous hourly analyst cadence when upgrading an older state file.
    if not state.get("analyst_fetched_at") and state.get("fetched_at"):
        state["analyst_fetched_at"] = state["fetched_at"]

    if upload is None:
        from backend.us_macro_news import upload_json as upload

    changed_news = False
    changed_schedule = state.get("indicator_display_version") != 1 and any(p.get("periods") for p in pair_economic_items(state.get("items") or []))
    from backend.us_macro_news import within_news_retention
    existing_news = state.get("news")
    if isinstance(existing_news, list) and any(not within_news_retention(row, now) for row in existing_news):
        add_news(state, [], now, upload)
        changed_news = True
    analyst_symbols = analyst_top100_symbols(analyst_top100_path)
    # The minute timer already runs; synchronize existing analyst news with the
    # latest complete ranking without touching the TradingView request cadence.
    try:
        removed = prune_analyst_news(state, analyst_symbols, now, upload)
        if removed:
            changed_news = True
            print("[us-econ-calendar] analyst_scope_removed=%d" % removed, flush=True)
    except Exception as exc:
        print("[us-econ-calendar] analyst_scope_prune_error=%s" % type(exc).__name__, flush=True)
    # The minute timer only checks the saved schedule. No API is called unless a
    # full refresh is due or an individual event reaches its next poll offset.
    soon = upcoming_news(state, now)
    if soon:
        add_news(state, soon, now, upload)
        changed_news = True
        print("[us-econ-calendar] upcoming_news=%d" % len(soon), flush=True)

    cache = state.get("names") if isinstance(state.get("names"), dict) else {}
    items = state.get("items") if isinstance(state.get("items"), list) else []
    earnings = state.get("earnings") if isinstance(state.get("earnings"), list) else []
    corp = state.get("corp") if isinstance(state.get("corp"), list) else []
    # 배당 off (us_corp_calendar.DIVIDEND_ON): drop the 배당 rows already in the schedule.
    from backend.us_corp_calendar import DIVIDEND_ON
    if not DIVIDEND_ON and any(isinstance(row, dict) and row.get("kind") == "dividend" for row in corp):
        before = len(corp)
        corp = [row for row in corp if not (isinstance(row, dict) and row.get("kind") == "dividend")]
        state["corp"] = corp
        changed_schedule = True
        print("[us-econ-calendar] dividend_rows_removed=%d" % (before - len(corp)), flush=True)
    economic_poll = state.get("economic_poll") if isinstance(state.get("economic_poll"), dict) else {}
    earnings_poll = state.get("earnings_poll") if isinstance(state.get("earnings_poll"), dict) else {}
    earnings_tbd_poll = state.get("earnings_tbd_poll") if isinstance(state.get("earnings_tbd_poll"), dict) else {}
    fed_events = state.get("fed_events") if isinstance(state.get("fed_events"), list) else []

    # 0) Fed official schedule: independent hourly refresh; no TradingView quota or AI calls.
    # A format upgrade invalidates only the Fed schedule cache, retaining the existing retry throttle.
    fed_refresh_state = state if state.get("fed_calendar_format_version") == FED_CALENDAR_FORMAT_VERSION else {**state, "fed_calendar_fetched_at": None}
    if refresh_due(fed_refresh_state, "fed_calendar_fetched_at", "fed_calendar_refresh_attempted_at", now):
        state["fed_calendar_refresh_attempted_at"] = now.isoformat()
        try:
            fed_pages = fed_calendar_fetcher(now)
            updated_fed_events = build_fed_events(fed_pages, now)
            if updated_fed_events != fed_events:
                fed_events = updated_fed_events
                changed_schedule = True
            state["fed_calendar_fetched_at"] = now.isoformat()
            state["fed_calendar_format_version"] = FED_CALENDAR_FORMAT_VERSION
            state.pop("fed_calendar_refresh_attempted_at", None)
            print("[us-econ-calendar] fed_calendar=%d changed=%s" %
                  (len(fed_events), str(updated_fed_events != state.get("fed_events", [])).lower()), flush=True)
        except Exception as exc:
            print("[us-econ-calendar] fed_calendar_error=%s" %
                  (str(exc) or type(exc).__name__), flush=True)

    # 1) Economic calendar: independent hourly refresh + event-time polling.
    economic_full_due = refresh_due(state, "fetched_at", "economic_refresh_attempted_at", now)
    economic_due = poll_due_items(items, economic_poll, now, _needs_economic_actual)
    if economic_full_due or economic_due:
        if consume_request(state):
            if economic_full_due:
                state["economic_refresh_attempted_at"] = now.isoformat()
            mark_poll_attempt(economic_poll,
                              _active_poll_items(items, now, _needs_economic_actual) if economic_full_due else economic_due,
                              now)
            if translate_names is None:
                from backend.us_macro_news import translate
                translate_names = lambda names: translate(names)[0]
            try:
                rows = fetcher(now)
                updated_items = build(rows, cache, translate_names)
                paired_ids={key for p in pair_economic_items(updated_items) if p.get("periods") for key in p["event_ids"]}
                fresh_news = [n for n in (release_news(i, now) for i in
                              new_releases(items, updated_items, now) if i["id"] not in paired_ids) if n]
                if fresh_news:
                    add_news(state, fresh_news, now, upload)
                    changed_news = True
                    print("[us-econ-calendar] release_news=%d" % len(fresh_news), flush=True)
                items = updated_items
                state["items"] = items
                if economic_full_due:
                    state["fetched_at"] = now.isoformat()
                    state.pop("economic_refresh_attempted_at", None)
                # A full refresh also checks events first discovered in this response.
                if economic_full_due:
                    mark_poll_attempt(economic_poll,
                                      _active_poll_items(items, now, _needs_economic_actual), now)
                prune_poll_state(economic_poll, items, now, _needs_economic_actual)
                changed_schedule = True
                print("[us-econ-calendar] economic_poll=%d full=%s" %
                      (len(economic_due), str(economic_full_due).lower()), flush=True)
            except Exception as exc:
                if economic_full_due:
                    state["economic_refresh_attempted_at"] = now.isoformat()
                mark_poll_failure(economic_poll,
                                  _active_poll_items(items, now, _needs_economic_actual) if economic_full_due else economic_due,
                                  now)
                print("[us-econ-calendar] fetch_error=%s" % (str(exc) or type(exc).__name__), flush=True)
        else:
            print("[us-econ-calendar] economic_skip=daily_limit", flush=True)

    # The same saved pair is checked every tick, without a new API request.
    combined_releases=paired_releases(items,state.get("news"),now)
    if combined_releases:
        add_news(state,combined_releases,now,upload)
        changed_news=True
    if attach_existing_indicator_intros(state,now,upload):
        changed_news=True
    # 2) Earnings: full market refresh hourly; due releases use targeted batches of
    # at most 50 symbols. This runs independently from economic polling in the same tick.
    earnings_full_due = refresh_due(state, "earnings_fetched_at", "earnings_refresh_attempted_at", now)
    earnings_due = poll_due_items(earnings, earnings_poll, now, _needs_timed_earnings_actual,
                                  _earnings_poll_offsets)
    tbd_due = tbd_poll_due_items(earnings, earnings_tbd_poll, now, int(state.get("requests", 0) or 0))
    earnings_due = earnings_due + [item for item in tbd_due if item not in earnings_due]
    if earnings_full_due:
        if consume_request(state):
            state["earnings_refresh_attempted_at"] = now.isoformat()
            mark_tbd_poll(earnings_tbd_poll, _tbd_poll_active(earnings, now), now)
            mark_poll_attempt(earnings_poll,
                              _active_poll_items(earnings, now, _needs_timed_earnings_actual), now,
                              _earnings_poll_offsets)
            previous_earnings = earnings
            try:
                earn_rows = earnings_fetcher(now)
                updated_earnings = build_earnings(earn_rows, now)
                fresh_earn = [n for n in (earnings_news(i, now) for i in
                              new_earnings(previous_earnings, updated_earnings, now)) if n]
                if fresh_earn:
                    add_news(state, fresh_earn, now, upload)
                    changed_news = True
                    print("[us-econ-calendar] earnings_news=%d" % len(fresh_earn), flush=True)
                earnings = updated_earnings
                state["earnings_fetched_at"] = now.isoformat()
                state.pop("earnings_refresh_attempted_at", None)
                mark_poll_attempt(earnings_poll,
                                  _active_poll_items(earnings, now, _needs_timed_earnings_actual), now,
                                  _earnings_poll_offsets)
                prune_poll_state(earnings_poll, earnings, now, _needs_timed_earnings_actual)
                changed_schedule = True
                print("[us-econ-calendar] earnings_full=%d" % len(earn_rows), flush=True)
            except Exception as exc:
                state["earnings_refresh_attempted_at"] = now.isoformat()
                mark_poll_failure(earnings_poll,
                                  _active_poll_items(earnings, now, _needs_timed_earnings_actual), now)
                print("[us-econ-calendar] earnings_error=%s" % (str(exc) or type(exc).__name__), flush=True)
        else:
            print("[us-econ-calendar] earnings_skip=daily_limit", flush=True)
    elif earnings_due:
        due_symbols = sorted({item.get("symbol") for item in earnings_due if item.get("symbol")})
        missing_symbol = any(not item.get("symbol") for item in earnings_due)
        # Ask in the same request for other releases still waiting for results (MU 2026-12-18 was
        # left out of NKE's 06:27 check). Only fill the room left in the last batch, so this never
        # adds a request; their own check schedule is left as it is.
        pending = _active_poll_items(earnings, now, _needs_timed_earnings_actual) + _tbd_poll_active(earnings, now)
        extra_symbols = sorted({item.get("symbol") for item in pending if item.get("symbol")} - set(due_symbols))
        extra_symbols = extra_symbols[:(-len(due_symbols)) % 50] if due_symbols else []
        due_symbols = due_symbols + extra_symbols
        batches = [None] if missing_symbol or not due_symbols else list(chunks(due_symbols, 50))
        for batch in batches:
            selected = earnings_due if batch is None else [item for item in earnings_due if item.get("symbol") in batch]
            if not selected:
                continue
            if not consume_request(state):
                print("[us-econ-calendar] earnings_skip=daily_limit remaining=%d" %
                      len(earnings_due), flush=True)
                break
            mark_poll_attempt(earnings_poll, [item for item in selected if item.get("time_tbd") is not True],
                              now, _earnings_poll_offsets)
            mark_tbd_poll(earnings_tbd_poll, selected, now)
            previous_earnings = earnings
            try:
                earn_rows = earnings_fetcher(now, symbols=batch) if batch else earnings_fetcher(now)
                updated_earnings = build_earnings(earn_rows, now)
                merged_earnings = merge_earnings(earnings, updated_earnings, batch)
                fresh_earn = [n for n in (earnings_news(i, now) for i in
                              new_earnings(previous_earnings, merged_earnings, now)) if n]
                if fresh_earn:
                    add_news(state, fresh_earn, now, upload)
                    changed_news = True
                    print("[us-econ-calendar] earnings_news=%d" % len(fresh_earn), flush=True)
                earnings = merged_earnings
                prune_poll_state(earnings_poll, earnings, now, _needs_timed_earnings_actual)
                changed_schedule = True
                print("[us-econ-calendar] earnings_poll=%d symbols=%d pending_added=%d" %
                      (len(selected), len(batch) if batch else 0,
                       len([symbol for symbol in batch or [] if symbol in extra_symbols])), flush=True)
            except Exception as exc:
                mark_poll_failure(earnings_poll, selected, now)
                print("[us-econ-calendar] earnings_error=%s" % (str(exc) or type(exc).__name__), flush=True)

    # 2b) Reported earnings that still have no article (e.g. 시간 미정 rows whose results came
    # in an hourly refresh after polling ended). Local state only, no TradingView request.
    unreported = missing_earnings_news(earnings, state.get("news"), now)
    if unreported:
        add_news(state, unreported, now, upload)
        changed_news = True
        print("[us-econ-calendar] earnings_news_missing=%d" % len(unreported), flush=True)

    # 2c) Articles whose numbers TradingView revised after the news window. Local state only.
    revised = revised_earnings_news(earnings, state.get("news"), now)
    if revised:
        add_news(state, revised, now, upload)
        changed_news = True
        print("[us-econ-calendar] earnings_news_revised=%d" % len(revised), flush=True)

    # 3) Analyst news remains on its existing hourly cadence and is not part of
    # the event-time release polling path.
    if refresh_due(state, "analyst_fetched_at", "analyst_refresh_attempted_at", now):
        if analyst_symbols is None:
            print("[us-econ-calendar] analyst_skip=scope_unavailable", flush=True)
        elif consume_request(state):
            state["analyst_refresh_attempted_at"] = now.isoformat()
            try:
                from backend import us_analyst_news
                candidates = us_analyst_news.new_items(
                    (analyst_fetcher or us_analyst_news.fetch)(), state, now, allowed_symbols=analyst_symbols)
                fresh_analyst = [row for row in candidates if analyst_in_top100(row, analyst_symbols)]
                print("[us-econ-calendar] analyst_scope symbols=%d candidates=%d accepted=%d" %
                      (len(analyst_symbols), len(candidates), len(fresh_analyst)), flush=True)
                if fresh_analyst:
                    add_news(state, fresh_analyst, now, upload)
                    changed_news = True
                    print("[us-econ-calendar] analyst_news=%d" % len(fresh_analyst), flush=True)
                state["analyst_fetched_at"] = now.isoformat()
                state.pop("analyst_refresh_attempted_at", None)
            except Exception as exc:
                print("[us-econ-calendar] analyst_error=%s" % (str(exc) or type(exc).__name__), flush=True)
        else:
            print("[us-econ-calendar] analyst_skip=daily_limit", flush=True)

    # 3b) 큰 옵션 거래: rows the separate option-flow job saved (own timer, Alpaca). File read only.
    # While the job is switched off, no rows are handed over and the ones already published go.
    try:
        from backend.us_option_flow_news import OPTION_FLOW_ON, rows_to_publish
        if OPTION_FLOW_ON:
            option_rows = rows_to_publish(state, now)
            if option_rows:
                add_news(state, option_rows, now, upload)
                changed_news = True
                print("[us-econ-calendar] option_flow_news=%d" % len(option_rows), flush=True)
        else:
            removed = remove_option_flow_news(state, now, upload)
            if removed:
                changed_news = True
                print("[us-econ-calendar] option_flow_removed=%d" % removed, flush=True)
    except Exception as exc:
        print("[us-econ-calendar] option_flow_error=%s" % type(exc).__name__, flush=True)

    # 3c) 장전 개미 인기종목 기술적 신호: rows the separate pre-market job saved (own timer). File read only.
    try:
        from backend.us_ta_premarket_news import TA_PREMARKET_ON, rows_to_publish as ta_rows_to_publish
        if TA_PREMARKET_ON:
            ta_rows = ta_rows_to_publish(state, now)
            if ta_rows:
                add_news(state, ta_rows, now, upload)
                changed_news = True
                print("[us-econ-calendar] ta_premarket_news=%d" % len(ta_rows), flush=True)
    except Exception as exc:
        print("[us-econ-calendar] ta_premarket_error=%s" % type(exc).__name__, flush=True)

    # 4) Dividend / IPO refresh stays on its existing six-hour schedule.
    if economic_full_due or earnings_full_due:
        last_corp = _parse_datetime(state.get("corp_fetched_at"))
        corp_due = last_corp is None or now - last_corp >= dt.timedelta(hours=6)
        if corp_due and state["requests"] + 2 <= DAILY_REQUESTS:
            try:
                from backend import us_corp_calendar
                start, end = window(now)
                corp, corp_news, used = us_corp_calendar.update(state, now, start, end)
                state["requests"] += used
                if corp_news:
                    add_news(state, corp_news, now, upload)
                    changed_news = True
                    print("[us-econ-calendar] corp_news=%d" % len(corp_news), flush=True)
                if used:
                    changed_schedule = True
            except Exception as exc:
                print("[us-econ-calendar] corp_error=%s" % (str(exc) or type(exc).__name__), flush=True)

    prune_tbd_poll(earnings_tbd_poll, earnings, now)
    state.update(items=items, earnings=earnings, corp=corp, fed_events=fed_events, names=cache,
                 economic_poll=economic_poll, earnings_poll=earnings_poll,
                 earnings_tbd_poll=earnings_tbd_poll)
    # 일정 rows leave as soon as their result is in (same tick as the result news) or past deadline.
    try:
        removed = prune_schedule_news(state, now, upload)
        if removed:
            changed_news = True
            print("[us-econ-calendar] schedule_news_removed=%d" % removed, flush=True)
    except Exception as exc:
        print("[us-econ-calendar] schedule_news_prune_error=%s" % type(exc).__name__, flush=True)
    weekly = state.get("fed_weekly_events", [])
    weekly_attempted = _parse_datetime(state.get("fed_weekly_attempted_at"))
    # Poll the public export at most once an hour, including after rate limits.
    if fed_weekly_fetcher and (weekly_attempted is None or now - weekly_attempted >= dt.timedelta(hours=1)):
        state["fed_weekly_attempted_at"] = now.isoformat()
        try:
            updated = build_fed_weekly_events(fed_weekly_fetcher(), now)
            changed_schedule |= updated != weekly
            weekly = state["fed_weekly_events"] = updated
        except Exception as exc:
            print("[us-econ-calendar] fed_weekly_error=%s" % type(exc).__name__, flush=True)
    trump_events = state.get("trump_schedule_events", [])
    trump_attempted = _parse_datetime(state.get("trump_schedule_attempted_at"))
    if trump_calendar_fetcher and (trump_attempted is None or now - trump_attempted >= dt.timedelta(hours=1)):
        state["trump_schedule_attempted_at"] = now.isoformat()
        try:
            updated = build_trump_events(trump_calendar_fetcher(now), now)
            changed_schedule |= updated != trump_events
            trump_events = state["trump_schedule_events"] = updated
        except Exception as exc:
            print("[us-econ-calendar] trump_calendar_error=%s" % type(exc).__name__, flush=True)
    if changed_schedule:
        official_keys = {(event.get("speaker"), event.get("time")) for event in fed_events}
        start, end = window(now)
        supplements = [
            event for event in weekly
            if (event["speaker"], event["time"]) not in official_keys
            and start <= _parse_datetime(event["time"]).timestamp() <= end
        ]
        upload({"ok": True, "generated_at": now.isoformat(),
                "items": combine_schedule_items(items, earnings, corp + trump_events, fed_events + supplements)}, OBJECT_KEY)
        state["indicator_display_version"]=1
    write_state(state, state_path)

    # Opt-in via the existing calendar service unit; test/dev invocations stay read-only.
    # The AI engine, prompt, retries and its own dedupe state remain separate.
    if os.environ.get("GAEMI_FED_OWN_NEWS_ENABLED") == "1":
        try:
            from backend.us_fed_own_news import run_scheduled_events

            def publish_fed_own_news(fresh):
                add_news(state, fresh, now, upload)
                write_state(state, state_path)

            fed_ai = run_scheduled_events(fed_events, now, on_news=publish_fed_own_news)
            if fed_ai.get("generated"):
                changed_news = True
            print("[us-econ-calendar] fed_own_news=%s generated=%d" % (
                fed_ai.get("status", "unknown"), int(fed_ai.get("generated", 0) or 0)), flush=True)
        except Exception as exc:
            # A Fed AI failure must never stop the existing calendar or economic releases.
            print("[us-econ-calendar] fed_own_news_error=%s" %
                  (str(exc) or type(exc).__name__), flush=True)

    print("[us-econ-calendar] status=%s economic=%d earnings=%d requests_today=%d" % (
        "published" if changed_schedule or changed_news else "skipped",
        len(items), len(earnings), state["requests"]), flush=True)
    return {"status": "published" if changed_schedule or changed_news else "skipped",
            "items": len(items), "earnings": len(earnings), "requests": state["requests"]}

def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    status = 0
    try:
        run(fed_weekly_fetcher=fetch_fed_weekly, trump_calendar_fetcher=fetch_trump_calendar)
    except Exception as exc:
        print("[us-econ-calendar] failed=" + type(exc).__name__, flush=True)
        status = 1
    # Separate step: a TOP100 copy failure never affects the calendar run.
    try:
        from backend.us_top100_publish import publish_top100
        print("[us-top100] " + publish_top100(), flush=True)
    except Exception as exc:
        print("[us-top100] failed=" + type(exc).__name__, flush=True)
    # TradingView category headlines are intentionally disabled.
    # The separate own-news analyst flow above remains enabled.
    # Independent The Block feed: five-minute gate and separate state/object.
    if os.environ.get("GROQ_API_KEY"):
        try:
            from backend.us_bitcoin_own_news import run as run_bitcoin_news
            btc_news = run_bitcoin_news()
            if btc_news.get("status") != "not_due":
                print("[bitcoin-own-news] " + json.dumps(btc_news, ensure_ascii=False), flush=True)
        except Exception as exc:
            print("[bitcoin-own-news] failed=" + type(exc).__name__, flush=True)
    # Whole-provider BeInCrypto Korean market/sector/stock news, with the existing shared quota.
    if os.environ.get("GROQ_API_KEY"):
        try:
            from backend.us_beincrypto_ko import run as run_beincrypto_news
            bic_news=run_beincrypto_news()
            if bic_news.get("status")!="not_due":
                print("[beincrypto-ko] "+json.dumps(bic_news,ensure_ascii=False),flush=True)
        except Exception as exc:
            print("[beincrypto-ko] failed="+type(exc).__name__,flush=True)
    # Hourly sector news (backend/us_sector_news.py) is switched off for now (2026-12-15):
    # no new 업종 articles or sector keywords. The module stays so it can be turned back on.
    return status


if __name__ == "__main__":
    sys.exit(main())
