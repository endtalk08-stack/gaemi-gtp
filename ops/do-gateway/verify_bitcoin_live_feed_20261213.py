"""Read only: verify actual public API and frontend code, no collection or publication."""
import urllib.request,json,pathlib
p=pathlib.Path("/var/lib/gaemigtp-news/us-bitcoin-own-news-state.json")
if p.exists():
    d=json.loads(p.read_text());print("BTC_STATE="+json.dumps({"last_checked":d.get("last_checked"),"count":len(d.get("items",[])),"attempt_counts":[v.get("count") for v in d.get("attempts",{}).values()],"dirty":d.get("dirty")}),flush=True)
url="https://gaemigtp-main.pages.dev/news/macro/us"
try:
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Cache-Control":"no-cache"}),timeout=20) as r: data=json.load(r)
    btc=[x for x in data.get("items",[]) if x.get("article_format")=="bitcoin_two_sentence_summary"]
    print("LIVE_NEWS="+json.dumps({"ok":data.get("ok"),"total":len(data.get("items",[])),"btc":btc},ensure_ascii=False),flush=True)
except Exception as e: print("LIVE_ERROR="+type(e).__name__+":"+str(e)[:150],flush=True)
