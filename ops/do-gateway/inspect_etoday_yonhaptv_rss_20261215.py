"""Read-only inspection of Etoday (이투데이) and Yonhap News TV (연합뉴스TV) RSS feeds.

Fetches the official RSS index pages, discovers feed URLs, then fetches each
economy/market/world feed twice (a few minutes apart) and prints what one item
contains: tags, field lengths, raw sample items, update cadence, and items that
mention US stocks. Nothing is written to disk and no service is touched.
"""
import html, json, re, statistics, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

UA = "Mozilla/5.0 (compatible; gaemiGTP-news/1.0; RSS inspection)"
INDEX_PAGES = [
    "https://www.etoday.co.kr/rss",
    "https://www.etoday.co.kr/rss/",
    "https://www.etoday.co.kr/rss/rss.php",
    "https://rss.etoday.co.kr/",
    "https://www.etoday.co.kr/",
    "https://www.yonhapnewstv.co.kr/rss",
    "https://www.yonhapnewstv.co.kr/add/rss",
    "https://www.yonhapnewstv.co.kr/browse/rss",
    "https://www.yonhapnewstv.co.kr/",
]
SEED_FEEDS = [
    "https://rss.etoday.co.kr/eto/etoday_news_all.xml",
    "http://rss.etoday.co.kr/eto/etoday_news_all.xml",
    "https://www.yonhapnewstv.co.kr/browse/feed/",
    "https://www.yonhapnewstv.co.kr/category/news/economy/feed/",
]
FEED_HINT = re.compile(r"(feed|rss|news|economy|market|stock|finance|international|world|global|industry|it|경제|증권|증시|국제|해외|마켓|산업)", re.I)
US_STOCKS = {
    "테슬라": "TSLA", "엔비디아": "NVDA", "애플": "AAPL", "마이크로소프트": "MSFT", "아마존": "AMZN",
    "알파벳": "GOOGL", "구글": "GOOGL", "메타": "META", "브로드컴": "AVGO", "AMD": "AMD", "인텔": "INTC",
    "넷플릭스": "NFLX", "팔란티어": "PLTR", "마이크론": "MU", "퀄컴": "QCOM", "오라클": "ORCL",
    "코인베이스": "COIN", "스트래티지": "MSTR", "마이크로스트래티지": "MSTR", "아이온큐": "IONQ",
    "로빈후드": "HOOD", "월마트": "WMT", "코스트코": "COST", "보잉": "BA", "나이키": "NKE",
    "디즈니": "DIS", "JP모건": "JPM", "골드만삭스": "GS", "버크셔": "BRK.B", "일라이릴리": "LLY",
    "노보노디스크": "NVO", "TSMC": "TSM", "ASML": "ASML", "슈퍼마이크로": "SMCI",
    "어도비": "ADBE", "세일즈포스": "CRM", "스타벅스": "SBUX", "맥도날드": "MCD", "엑손모빌": "XOM",
    "셰브런": "CVX", "유나이티드헬스": "UNH", "화이자": "PFE", "모더나": "MRNA", "우버": "UBER",
    "에어비앤비": "ABNB", "쇼피파이": "SHOP", "스노우플레이크": "SNOW", "코어위브": "CRWV",
    "써클": "CRCL", "리게티": "RGTI", "디웨이브": "QBTS", "블랙록": "BLK", "비자카드": "V",
    "마스터카드": "MA", "페이팔": "PYPL", "ARM": "ARM", "암홀딩스": "ARM", "델테크놀로지스": "DELL",
    "IBM": "IBM", "시스코": "CSCO", "램리서치": "LRCX", "어플라이드머티리얼즈": "AMAT",
    "QQQ": "QQQ", "SPY": "SPY", "SOXL": "SOXL", "TQQQ": "TQQQ",
}
MARKET_WORDS = ["뉴욕증시", "나스닥", "S&P", "다우", "월가", "미국 증시", "미 증시", "서학개미", "미국 주식", "필라델피아반도체"]
TICKER_RE = re.compile(r"\((?:NASDAQ|NYSE|나스닥|뉴욕)?[:：]?\s*([A-Z]{1,5})\)")


def fetch(url, limit=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5"})
    with urllib.request.urlopen(req, timeout=12) as r:
        hdr = {k: r.headers.get(k) for k in ("Content-Type", "Last-Modified", "ETag", "Cache-Control", "Expires", "Age")}
        return r.status, r.geturl(), hdr, r.read(limit)


def text_of(raw):
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def discover(page_url):
    out = {"page": page_url}
    try:
        status, final, hdr, raw = fetch(page_url, 1_500_000)
    except Exception as e:
        out.update(error=type(e).__name__, detail=str(e)[:200])
        return out, []
    body = text_of(raw)
    links = set()
    for m in re.finditer(r"""(?:href|value|data-url)\s*=\s*["']([^"']+)["']""", body, re.I):
        u = urllib.parse.urljoin(final, html.unescape(m.group(1)))
        if re.search(r"\.xml(\?|$)|/rss|rss\.|/feed", u, re.I) and u.startswith("http") and u.rstrip("/") != final.rstrip("/"):
            links.add(u)
    for m in re.finditer(r"https?://[A-Za-z0-9._/-]+\.xml", body):
        links.add(m.group(0))
    terms = []
    plain = re.sub(r"\s+", " ", strip_tags(re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body)))
    for kw in ("저작권", "이용약관", "무단", "재배포", "상업적", "영리", "비상업", "개인", "출처", "RSS 서비스", "RSS는"):
        for m in re.finditer(re.escape(kw), plain):
            terms.append(plain[max(0, m.start() - 150): m.end() + 250])
            if len(terms) >= 8:
                break
    out.update(status=status, final=final, bytes=len(raw), feed_links=sorted(links)[:120], terms_snippets=list(dict.fromkeys(terms))[:8])
    return out, sorted(links)


def local(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def ns_name(tag):
    if "}" not in tag:
        return tag
    ns, name = tag[1:].split("}", 1)
    short = {"http://purl.org/dc/elements/1.1/": "dc", "http://purl.org/rss/1.0/modules/content/": "content",
             "http://search.yahoo.com/mrss/": "media", "http://www.w3.org/2005/Atom": "atom"}.get(ns, ns)
    return short + ":" + name


def parse_feed(url):
    status, final, hdr, raw = fetch(url)
    root = ET.fromstring(raw)
    ch = root.find("channel")
    items = root.findall("./channel/item") or root.findall("{http://www.w3.org/2005/Atom}entry")
    channel = {}
    if ch is not None:
        for c in ch:
            if c.tag != "item" and len(c) == 0:
                channel[ns_name(c.tag)] = (c.text or "").strip()[:300]
    return status, final, hdr, raw, channel, items


def item_dict(it):
    d = {}
    for c in it:
        key = ns_name(c.tag)
        val = (c.text or "").strip()
        if c.attrib:
            val = (val + " " + json.dumps(c.attrib, ensure_ascii=False)).strip()
        d.setdefault(key, []).append(val)
    return d


def guid_of(it):
    return (it.findtext("guid") or it.findtext("link") or it.findtext("title") or "").strip()


def us_hits(title, desc):
    blob = title + " " + desc
    names = sorted({f"{k}({v})" for k, v in US_STOCKS.items() if k in blob})
    words = [w for w in MARKET_WORDS if w in blob]
    tick = sorted(set(TICKER_RE.findall(blob)))
    return names, words, tick


def report(url, first, second=None):
    status, final, hdr, raw, channel, items = first
    tag_count, lens = {}, {}
    for it in items:
        for k, vals in item_dict(it).items():
            tag_count[k] = tag_count.get(k, 0) + 1
            lens.setdefault(k, []).append(len(strip_tags(vals[0])))
    dates = []
    for it in items:
        pd = it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")
        try:
            dates.append(parsedate_to_datetime(pd).timestamp())
        except Exception:
            pass
    dates.sort(reverse=True)
    gaps = [round((a - b) / 60, 1) for a, b in zip(dates, dates[1:])]
    cadence = {
        "newest": time.strftime("%Y-%m-%d %H:%M", time.gmtime(dates[0] + 9 * 3600)) + " KST" if dates else None,
        "oldest": time.strftime("%Y-%m-%d %H:%M", time.gmtime(dates[-1] + 9 * 3600)) + " KST" if dates else None,
        "span_hours": round((dates[0] - dates[-1]) / 3600, 1) if len(dates) > 1 else None,
        "median_gap_min": statistics.median(gaps) if gaps else None,
        "newest_age_min": round((time.time() - dates[0]) / 60, 1) if dates else None,
    }
    if second is not None:
        old = {guid_of(i) for i in items}
        new = [i for i in second[5] if guid_of(i) not in old]
        cadence["new_items_after_recheck"] = len(new)
        cadence["new_titles_after_recheck"] = [(i.findtext("title") or "").strip()[:80] for i in new[:5]]
        cadence["recheck_headers"] = {k: second[2].get(k) for k in ("Last-Modified", "ETag")}
    us = []
    for it in items:
        t = (it.findtext("title") or "").strip()
        d = strip_tags(it.findtext("description") or "")
        names, words, tick = us_hits(t, d)
        if names or words or tick:
            us.append({"title": t[:120], "link": (it.findtext("link") or "").strip(), "pubDate": it.findtext("pubDate"),
                       "category": [c.text for c in it.findall("category")][:4], "stocks": names, "market_words": words,
                       "tickers_in_text": tick, "desc_head": d[:160]})
    print("RSS_FEED=" + json.dumps({
        "url": url, "status": status, "final": final, "headers": hdr, "bytes": len(raw), "channel": channel,
        "item_count": len(items), "item_tags": tag_count,
        "field_text_len": {k: {"min": min(v), "median": int(statistics.median(v)), "max": max(v)} for k, v in lens.items()},
        "cadence": cadence, "titles": [((i.findtext("pubDate") or "")[:25], (i.findtext("title") or "").strip()[:90]) for i in items[:8]], "us_related_count": len(us), "us_related": us[:12],
    }, ensure_ascii=False), flush=True)
    for it in items[:2]:
        print("RSS_RAW_ITEM=" + json.dumps({"url": url, "xml": ET.tostring(it, encoding="unicode")[:2500]}, ensure_ascii=False), flush=True)


def main():
    discovered = []
    for page in INDEX_PAGES:
        info, links = discover(page)
        print("RSS_INDEX=" + json.dumps(info, ensure_ascii=False), flush=True)
        discovered += links
    extra_pages = [u for u in dict.fromkeys(discovered)
                   if ("etoday.co.kr" in u or "yonhapnewstv.co.kr" in u) and re.search(r"rss", u, re.I)
                   and not re.search(r"\.xml(\?|$)|/feed/?$", u, re.I) and u not in INDEX_PAGES][:6]
    for page in extra_pages:
        info, links = discover(page)
        print("RSS_INDEX2=" + json.dumps(info, ensure_ascii=False), flush=True)
        discovered += links
    feeds, seen = [], set()
    discovered = sorted(dict.fromkeys(discovered), key=lambda u: 0 if re.search(r"\.xml(\?|$)|/feed/?$", u, re.I) else 1)
    for u in SEED_FEEDS + discovered:
        if not re.search(r"\.xml(\?|$)|/feed/?$|rss", u, re.I):
            continue
        key = u.replace("http://", "https://")
        if key in seen or not ("etoday.co.kr" in u or "yonhapnewstv.co.kr" in u):
            continue
        if u in SEED_FEEDS or FEED_HINT.search(u):
            seen.add(key)
            feeds.append(u)
    feeds = feeds[:24]
    print("RSS_PLAN=" + json.dumps(feeds), flush=True)
    first = {}
    for u in feeds:
        try:
            first[u] = parse_feed(u)
        except Exception as e:
            print("RSS_FEED=" + json.dumps({"url": u, "error": type(e).__name__, "detail": str(e)[:200]}, ensure_ascii=False), flush=True)
    wait = 120
    print(f"RSS_WAIT={wait}", flush=True)
    time.sleep(wait)
    for u, f in first.items():
        try:
            second = parse_feed(u)
        except Exception:
            second = None
        report(u, f, second)


if __name__ == "__main__":
    main()
