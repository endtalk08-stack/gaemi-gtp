"""Read-only: can the DigitalOcean server read the Google News Korea RSS?"""
import urllib.request, re
req = urllib.request.Request("https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko", headers={"User-Agent": "Mozilla/5.0 (compatible; gaemiGTP-news/1.0)"})
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read().decode("utf-8", "replace")
    titles = re.findall(r"<item><title>(.*?)</title>", body)
    print("GOOGLE status=%s items=%d first=%s" % (r.status, len(titles), titles[0][:60] if titles else "-"), flush=True)
except Exception as exc:
    print("GOOGLE error=%s" % exc, flush=True)
