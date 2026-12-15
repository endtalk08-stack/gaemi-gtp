"""One-off read-only: list Edaily RSS feeds and print every item title/summary of the stock-related feeds. No writes."""
import re, json, html, urllib.request, xml.etree.ElementTree as ET
UA = "Mozilla/5.0 (compatible; gaemiGTP-news/1.0; test)"
def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.geturl(), r.read(4_000_000)
def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
st, fin, raw = fetch("https://www.edaily.co.kr/rss")
body = raw.decode("utf-8", "replace")
print("RSS_LINKS=" + json.dumps(sorted(set(re.findall(r"""(?:href|value|data-url)=["\']([^"\']*(?:rss|xml)[^"\']*)""", body, re.I)))[:120], ensure_ascii=False), flush=True)
feeds = sorted(set(re.findall(r"https?://rss\.edaily\.co\.kr/[\w\-]+\.xml", body)) | {"http://rss.edaily.co.kr/stock_news.xml"})
labels = {}
for m in re.finditer(r'(?is)>([^<>]{1,30})</[^>]+>\s*(?:<[^>]+>\s*){0,6}[^<]*?(https?://rss\.edaily\.co\.kr/[\w\-]+\.xml)', body):
    labels.setdefault(m.group(2), clean(m.group(1)))
print("FEEDS=" + json.dumps({"status": st, "feeds": [[f, labels.get(f, "")] for f in feeds]}, ensure_ascii=False), flush=True)
for f in feeds:
    try:
        s, _, r = fetch(f)
        root = ET.fromstring(r)
        items = [e for e in root.iter() if e.tag.rsplit("}", 1)[-1].lower() == "item"]
        def g(e, n):
            return next((clean(x.text) for x in e if x.tag.rsplit("}", 1)[-1].lower() == n), "")
        rows = [{"t": g(e, "title"), "d": g(e, "description")[:160], "p": g(e, "pubdate")[5:22], "c": g(e, "category")} for e in items]
        print("FEED_ITEMS=" + json.dumps({"feed": f, "n": len(rows), "first": rows[0]["p"] if rows else "", "last": rows[-1]["p"] if rows else "",
              "rows": rows if any(k in f for k in ("stock", "market", "finance", "global")) else rows[:3]}, ensure_ascii=False), flush=True)
    except Exception as ex:
        print("FEED_ITEMS=" + json.dumps({"feed": f, "err": f"{type(ex).__name__}: {str(ex)[:100]}"}), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
