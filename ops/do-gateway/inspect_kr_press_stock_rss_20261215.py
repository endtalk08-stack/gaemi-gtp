"""Read-only check of Korean press RSS feeds for KR top-100 stock news.

Fetches each publisher's RSS index page, discovers stock/market feeds, reads
them twice (2 minutes apart), and prints item counts, freshness, summary
lengths, how many items name a KR top-100 trading-value stock, how many read
like a price-move reason article, and any terms/AI-use wording. Prints only;
writes no files and touches no service.
"""
import html, json, re, statistics, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

UA = "Mozilla/5.0 (compatible; gaemiGTP-news/1.0; RSS inspection)"
PUBS = {
    "인포스탁데일리": {"dom": "infostockdaily.co.kr", "index": ["https://www.infostockdaily.co.kr/rssIndex.html"],
                  "seed": ["https://www.infostockdaily.co.kr/rss/allArticle.xml", "https://www.infostockdaily.co.kr/rss/clickTop.xml"]},
    "비즈니스포스트": {"dom": "businesspost.co.kr", "index": ["https://www.businesspost.co.kr/2022/sub/rss.jsp?left_menu=14"],
                 "seed": ["https://www.businesspost.co.kr/rss/Article_5.xml", "https://www.businesspost.co.kr/rss/Article_3.xml", "https://www.businesspost.co.kr/rss/Article.xml"]},
    "한국경제": {"dom": "hankyung.com", "index": ["https://www.hankyung.com/feed", "https://www.hankyung.com/rss"],
             "seed": ["https://www.hankyung.com/feed/finance", "https://www.hankyung.com/feed/all-news"]},
    "매일경제": {"dom": "mk.co.kr", "index": ["https://www.mk.co.kr/rss", "https://www.mk.co.kr/rss/"],
             "seed": ["https://www.mk.co.kr/rss/50200011/", "https://www.mk.co.kr/rss/40300001/"]},
    "머니투데이": {"dom": "mt.co.kr", "index": ["https://www.mt.co.kr/rss", "https://news.mt.co.kr/rss.html", "https://www.mt.co.kr/"],
              "seed": ["https://rss.mt.co.kr/mt_news_stock.xml", "https://rss.mt.co.kr/mt_news.xml"]},
    "아시아경제": {"dom": "asiae.co.kr", "index": ["https://www.asiae.co.kr/rss/", "https://www.asiae.co.kr/rss/index.htm"],
              "seed": ["https://www.asiae.co.kr/rss/stock.htm", "https://www.asiae.co.kr/rss/all.htm"]},
    "뉴스핌": {"dom": "newspim.com", "index": ["https://www.newspim.com/rss", "https://www.newspim.com/rss/rssList"],
            "seed": ["https://www.newspim.com/rss/index", "https://rss.newspim.com/news/category/105"]},
    "서울경제": {"dom": "sedaily.com", "index": ["https://www.sedaily.com/RSS", "https://www.sedaily.com/rss"],
             "seed": ["https://www.sedaily.com/rss/Stock", "https://www.sedaily.com/rss/newsall"]},
    "파이낸셜뉴스": {"dom": "fnnews.com", "index": ["https://www.fnnews.com/rss", "https://www.fnnews.com/rss/"],
               "seed": ["https://www.fnnews.com/rss/r20/fn_realnews_stock.xml", "https://www.fnnews.com/rss/r20/fn_realnews_all.xml"]},
    "이데일리": {"dom": "edaily.co.kr", "index": ["https://www.edaily.co.kr/rss"],
             "seed": ["http://rss.edaily.co.kr/stock_news.xml", "http://rss.edaily.co.kr/edaily_news.xml"]},
}
STOCK_HINT = re.compile(r"(stock|증권|증시|market|finance|money|all|전체|newsall|realnews|Article_5|50200011|40300001|clickTop|allArticle|S1N)", re.I)
MOVE = re.compile(r"(특징주|급등|급락|상한가|하한가|강세|약세|상승|하락|신고가|신저가|52주|오름세|내림세|↑|↓|껑충|뚝|폭등|폭락|반등|주가)")
TERMS_KW = ("AI", "인공지능", "학습", "영리", "상업", "비상업", "무단", "재배포", "RSS")


def fetch(url, limit=4_000_000, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.geturl(), r.read(limit)


def text_of(raw):
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def plain(body):
    return strip_tags(re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body))


def term_snips(txt, limit=6):
    out = []
    for m in re.finditer(r"(AI|인공지능|학습|영리|비상업|상업적|무단|재배포|저작권)", txt):
        s = txt[max(0, m.start() - 90): m.end() + 110]
        if not any(s[20:120] in o for o in out):
            out.append(s)
        if len(out) >= limit:
            break
    return out


# ---- KR top-100 by trading value (Naver volume-top pages carry 거래대금) ----
def kr_top100():
    rows = []
    for sosok in (0, 1):
        try:
            _, _, raw = fetch(f"https://finance.naver.com/sise/sise_quant.naver?sosok={sosok}")
            body = text_of(raw)
            for tr in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", body):
                nm = re.search(r'class="tltle"[^>]*>([^<]+)<', tr)
                if not nm:
                    continue
                cells = [re.sub(r"<[^>]+>", " ", c) for c in re.findall(r'(?is)<td class="number"[^>]*>(.*?)</td>', tr)]
                nums = [(re.search(r"[\d,\.]+", c) or re.search(r"$", c)).group(0).replace(",", "") or "0" for c in cells]
                # columns: 현재가, 전일비, 등락률, 거래량, 거래대금(백만), ...
                val = float(nums[4]) if len(nums) > 4 else 0
                rows.append((val, html.unescape(nm.group(1)).strip(), sosok))
        except Exception as e:
            print("KR_TOP_ERR=" + json.dumps({"sosok": sosok, "err": f"{type(e).__name__}: {str(e)[:120]}"}), flush=True)
    rows.sort(reverse=True)
    seen, out = set(), []
    for v, n, s in rows:
        if n not in seen and not re.search(r"(KODEX|TIGER|KBSTAR|RISE|ACE|SOL|HANARO|KOSEF|PLUS|ARIRANG|레버리지|인버스|ETN)", n):
            seen.add(n)
            out.append(n)
        if len(out) >= 100:
            break
    return out


def discover(pub):
    found, info = [], []
    for page in pub["index"]:
        try:
            st, final, raw = fetch(page, 2_000_000)
            body = text_of(raw)
            links = set()
            for m in re.finditer(r"""(?:href|value|data-url|data-clipboard-text)\s*=\s*["']([^"']+)["']""", body, re.I):
                u = urllib.parse.urljoin(final, html.unescape(m.group(1)))
                if u.startswith("http") and pub["dom"] in u and re.search(r"\.xml|/rss|rss\.|/feed", u, re.I) and u.rstrip("/") != final.rstrip("/"):
                    links.add(u)
            for m in re.finditer(r"https?://[A-Za-z0-9._/%?=&-]*" + re.escape(pub["dom"]) + r"[A-Za-z0-9._/%?=&-]*", body):
                u = m.group(0)
                if re.search(r"\.xml|/rss/|rss\.|/feed", u, re.I):
                    links.add(u)
            info.append({"page": page, "status": st, "final": final, "links": len(links), "terms": term_snips(plain(body))})
            found += sorted(links)
        except Exception as e:
            info.append({"page": page, "error": f"{type(e).__name__}: {str(e)[:150]}"})
    return info, found


def parse(url):
    st, final, raw = fetch(url)
    root = ET.fromstring(raw)
    ch = root.find("channel")
    items = root.findall("./channel/item") or root.findall("{http://www.w3.org/2005/Atom}entry")
    chan = {}
    if ch is not None:
        for c in ch:
            if c.tag != "item" and len(c) == 0:
                chan[c.tag.split("}")[-1]] = (c.text or "").strip()[:200]
    rows = []
    for it in items:
        t = strip_tags(it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or "")
        d = strip_tags(it.findtext("description") or it.findtext("{http://www.w3.org/2005/Atom}summary") or "")
        c = strip_tags(it.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "")
        pd = it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or it.findtext("{http://www.w3.org/2005/Atom}updated")
        ts = None
        try:
            ts = parsedate_to_datetime(pd).timestamp()
        except Exception:
            try:
                ts = time.mktime(time.strptime(pd[:19], "%Y-%m-%dT%H:%M:%S")) if pd else None
            except Exception:
                ts = None
        link = (it.findtext("link") or "").strip()
        if not link:
            le = it.find("{http://www.w3.org/2005/Atom}link")
            link = le.get("href") if le is not None else ""
        rows.append({"t": t, "d": d, "c": c, "ts": ts, "link": link, "cat": [x.text for x in it.findall("category")][:3]})
    return st, final, chan, rows


def kst(ts):
    return time.strftime("%m-%d %H:%M", time.gmtime(ts + 9 * 3600)) if ts else None


def analyze(pubname, url, rows, rows2, chan, top):
    names_re = re.compile("|".join(sorted((re.escape(n) for n in top), key=len, reverse=True))) if top else None
    hit, reason, reason_samples, hit_samples, hit_names = 0, 0, [], [], {}
    for r in rows:
        blob = r["t"] + " " + r["d"][:300]
        ns = set(names_re.findall(blob)) if names_re else set()
        if ns:
            hit += 1
            for n in ns:
                hit_names[n] = hit_names.get(n, 0) + 1
            if len(hit_samples) < 4:
                hit_samples.append(r["t"][:90])
            if MOVE.search(r["t"]):
                reason += 1
                if len(reason_samples) < 6:
                    reason_samples.append({"title": r["t"][:100], "summary": (r["d"] or r["c"])[:160]})
    tss = sorted([r["ts"] for r in rows if r["ts"]], reverse=True)
    gaps = [(a - b) / 60 for a, b in zip(tss, tss[1:])]
    old = {r["link"] or r["t"] for r in rows}
    new = [r for r in (rows2 or []) if (r["link"] or r["t"]) not in old]
    dl = [len(r["d"]) for r in rows] or [0]
    cl = [len(r["c"]) for r in rows] or [0]
    teuk = sum(1 for r in rows if "특징주" in r["t"])
    print("FEED=" + json.dumps({
        "pub": pubname, "url": url, "items": len(rows), "channel_title": chan.get("title"),
        "channel_rights": {k: v for k, v in chan.items() if k.lower() in ("copyright", "rights", "description")},
        "newest_kst": kst(tss[0]) if tss else None, "oldest_kst": kst(tss[-1]) if tss else None,
        "newest_age_min": round((time.time() - tss[0]) / 60, 1) if tss else None,
        "median_gap_min": round(statistics.median(gaps), 1) if gaps else None,
        "new_after_2min": len(new) if rows2 is not None else None,
        "desc_len_median": int(statistics.median(dl)), "desc_len_max": max(dl),
        "content_len_median": int(statistics.median(cl)), "content_len_max": max(cl),
        "top100_name_items": hit, "top100_reason_items": reason, "teukjingju_titles": teuk,
        "top_names": sorted(hit_names.items(), key=lambda x: -x[1])[:10],
        "reason_samples": reason_samples, "hit_samples": hit_samples,
        "latest_titles": [(kst(r["ts"]), r["t"][:80]) for r in rows[:5]],
        "sample_link": rows[0]["link"] if rows else None,
    }, ensure_ascii=False), flush=True)


def article_terms(pubname, link):
    try:
        st, final, raw = fetch(link, 3_000_000)
        txt = plain(text_of(raw))
        snips = [s for s in term_snips(txt, 12) if re.search(r"(AI|인공지능|학습|무단|재배포|영리|상업)", s)]
        print("ARTICLE_TERMS=" + json.dumps({"pub": pubname, "link": link, "status": st, "snips": snips[:5]}, ensure_ascii=False), flush=True)
    except Exception as e:
        print("ARTICLE_TERMS=" + json.dumps({"pub": pubname, "link": link, "error": f"{type(e).__name__}: {str(e)[:120]}"}, ensure_ascii=False), flush=True)


def main():
    top = kr_top100()
    print("KR_TOP100=" + json.dumps({"count": len(top), "names": top}, ensure_ascii=False), flush=True)
    plan = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, (info, links) in zip(PUBS, pool.map(lambda p: discover(PUBS[p]), PUBS)):
            print("INDEX=" + json.dumps({"pub": name, "pages": info, "found": links[:60]}, ensure_ascii=False), flush=True)
            cands = []
            for u in PUBS[name]["seed"] + [l for l in links if STOCK_HINT.search(l)]:
                if u not in cands:
                    cands.append(u)
            plan[name] = cands[:6]
    print("PLAN=" + json.dumps(plan, ensure_ascii=False), flush=True)
    jobs = [(n, u) for n, us in plan.items() for u in us]

    def go(j):
        try:
            return j, parse(j[1]), None
        except Exception as e:
            return j, None, f"{type(e).__name__}: {str(e)[:150]}"
    first = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for (n, u), res, err in pool.map(go, jobs):
            if err:
                print("FEED=" + json.dumps({"pub": n, "url": u, "error": err}, ensure_ascii=False), flush=True)
            else:
                first[(n, u)] = res
    time.sleep(120)
    with ThreadPoolExecutor(max_workers=8) as pool:
        second = {j: res for j, res, err in pool.map(go, list(first))}
    links = {}
    for (n, u), (st, final, chan, rows) in first.items():
        r2 = second.get((n, u))
        analyze(n, u, rows, r2[3] if r2 else None, chan, top)
        if rows and rows[0]["link"] and n not in links:
            links[n] = rows[0]["link"]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda kv: article_terms(*kv), links.items()))


if __name__ == "__main__":
    main()
