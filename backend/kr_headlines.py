"""Korean top stories for the 헤드라인 caption widget (Google News RSS, securities and market economics).

Every 10 minutes (gaemigtp-kr-headlines.timer): read two search feeds, keep up to 30 relevant titles with their
source and link, and write R2 news/stocks/us/HEADLINES.json. Google refuses the same feed when it
is fetched from Cloudflare, so the DigitalOcean server reads it and the site only reads R2.
Nothing is translated or rewritten. If the feed fails, the last good list stays in R2.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import sys
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

def search_feed(query):
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})


# These exact two Google search feeds were verified from the existing DO server.
FEED = search_feed('(코스피 OR 코스닥 OR 증시 OR 주식시장 OR 주가 OR 나스닥 OR 뉴욕증시 OR "S&P 500" OR 증권) when:1d')
MACRO_FEED = search_feed('(연준 OR 기준금리 OR 소비자물가지수 OR 고용지표 OR 달러환율 OR 국채금리) when:1d')
FEEDS = (FEED, MACRO_FEED)
# Match market evidence in the title itself, not the publisher or article body.
STOCK = re.compile(r"코스피|코스닥|증시|증권|주식시장|주식투자|나스닥|다우지수|S&P\s*500|(?<![가-힣])주가|목표주가|시가총액|시총|상장폐지|상장기업|공모주|기업공개|\b(?:ETF|IPO|NYSE)\b|순매수|순매도|자사주|배당주|배당금|주주환원|증안펀드|투자의견", re.I)
MACRO = re.compile(r"연준|연방준비제도|FOMC|기준금리|금통위|한국은행|국채\s*금리|국고채|채권금리|소비자물가|생산자물가|고용\s*지표|비농업고용|실업률|달러(?:화|\s*(?:강세|약세|인덱스|지수|매수|매도))|환율|(?:\bCPI\b|\bPPI\b|\bPCE\b|\bGDP\b)", re.I)
PERSONAL_FINANCE = re.compile(r"예[·적 ]*적금|예금금리|적금금리|정기예금|주담대|주택담보대출|가계대출|대출금리|은행\s*상품|청약통장")
CORPORATE = re.compile(r"(?:반도체|AI|인공지능|자동차|바이오|제약|로봇|배터리|조선|방산|기업|상장사|삼성전자|SK하이닉스|엔비디아|테슬라|애플|마이크로소프트|브로드컴).{0,45}(?:실적|영업이익|매출|수주|공시|공급계약|투자계획|인수합병|증설)|(?:실적|영업이익|매출|수주|공시|공급계약|인수합병).{0,35}(?:반도체|AI|인공지능|자동차|바이오|제약|로봇|배터리|기업|상장사|삼성전자|SK하이닉스|엔비디아|테슬라|애플|마이크로소프트|브로드컴)", re.I)
NONMARKET = re.compile(r"프로야구|프로축구|골프대회|연예인|방송인|드라마|예능|가수|배우|사건[· ]?사고|살인|음주운전|교통사고|날씨|운세|로또")
STRONG_MARKET = re.compile(r"코스피|코스닥|증시|주식시장|나스닥|목표주가|(?<![가-힣])주가|시총|시가총액|(?:\bETF\b|\bIPO\b)|영업이익|매출|공시|상장", re.I)


def classify_title(title):
    # "이번 주가 ..." means "this week", not a share price.
    title = re.sub(r"(?:이번|지난|다음|첫|둘째|마지막)\s*주가(?=\s|$)", "", title)
    if NONMARKET.search(title) and not STRONG_MARKET.search(title):
        return None
    if STOCK.search(title) or CORPORATE.search(title):
        return "stock"
    if MACRO.search(title) and not PERSONAL_FINANCE.search(title):
        return "macro"
    return None
OBJECT_KEY = "news/stocks/us/HEADLINES.json"
MAX = 30


def text(value):
    value = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", value or "", flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def tag(block, name):
    m = re.search(r"<%s[^>]*>(.*?)</%s>" % (name, name), block, re.S)
    return text(m.group(1)) if m else ""


def parse(xml, *, limit=MAX):
    items = []
    for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
        source = tag(block, "source")[:40]
        title = tag(block, "title")
        # Google ends the title with " - 언론사"; the source is shown separately.
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)].strip()
        url = tag(block, "link")
        if not title or not url.startswith("https://"):
            continue
        try:
            published = parsedate_to_datetime(tag(block, "pubDate")).astimezone(dt.timezone.utc).isoformat()
        except (TypeError, ValueError):
            published = None
        items.append({"title": title[:160], "source": source, "url": url[:600], "published_at": published})
        if limit is not None and len(items) >= limit:
            break
    return items


def fetch(url=FEED, opener=urllib.request.urlopen):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; gaemiGTP-news/1.0)"})
    with opener(request, timeout=20) as response:
        return response.read().decode("utf-8", "replace")


def select_headlines(feeds):
    """Keep only explicit market headlines, remove duplicates, prefer stocks."""
    by_title = {}
    for xml in feeds:
        for item in parse(xml, limit=None):
            kind = classify_title(item["title"])
            if not kind:
                continue
            # Preserve the original title for display; normalize only dedup keys.
            key = re.sub(r"[\W_]+", "", item["title"].casefold())
            if not key:
                continue
            previous = by_title.get(key)
            if previous is None or (item["published_at"] or "") > (previous[0]["published_at"] or ""):
                by_title[key] = (item, kind)
    ordered = sorted(by_title.values(), key=lambda pair: pair[0]["published_at"] or "", reverse=True)
    selected = []
    urls = set()
    macro_count = 0
    for item, kind in ordered:
        if item["url"] in urls:
            continue
        # Market headlines dominate; at most six slots for macro-only items.
        if kind == "macro" and macro_count >= 6:
            continue
        selected.append(item)
        urls.add(item["url"])
        macro_count += kind == "macro"
        if len(selected) >= MAX:
            break
    return selected


def collect(fetcher=fetch):
    def read(url):
        try:
            return fetcher(url)
        except Exception as exc:
            print("[kr-headlines] fetch_error=" + type(exc).__name__, flush=True)
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(read, FEEDS))
    successful = [xml for xml in results if xml is not None]
    return select_headlines(successful), len(successful)


def run(now=None, *, fetcher=fetch, upload=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    if upload is None:
        from backend.us_macro_news import upload_json as upload
    items, feeds_ok = collect(fetcher)
    if not feeds_ok:
        return {"status": "fetch_failed"}
    if not items:
        print("[kr-headlines] empty_relevant_feed", flush=True)
        return {"status": "empty"}
    upload({"ok": True, "generated_at": now.isoformat(), "items": items}, OBJECT_KEY)
    print("[kr-headlines] published=%d feeds_ok=%d stock=%d macro=%d" %
          (len(items), feeds_ok, sum(classify_title(i["title"]) == "stock" for i in items),
           sum(classify_title(i["title"]) == "macro" for i in items)), flush=True)
    return {"status": "published", "items": len(items)}


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    try:
        run()
    except Exception as exc:
        print("[kr-headlines] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
