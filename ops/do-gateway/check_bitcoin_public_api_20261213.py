"""Read-only live endpoint diagnostics; no AI or state writes."""
import json, urllib.request, urllib.error, pathlib
urls=["https://gaemigtp-main.pages.dev/news/macro/us","https://cb1626e1.gaemigtp-main.pages.dev/news/macro/us","https://gaemigtp-main.pages.dev/frontend/widgets/news/us-macro-news.js"]
for url in urls:
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"application/json, */*","Cache-Control":"no-cache"})
        with urllib.request.urlopen(req,timeout=12) as r:
            raw=r.read(2000000).decode("utf-8","replace")
            out={"url":url,"final_url":r.geturl(),"http":r.status,"content_type":r.headers.get("Content-Type"),"length":len(raw)}
            try:
                data=json.loads(raw)
                out["ok"]=data.get("ok")
                out["count"]=len(data.get("items",[]))
                out["btc"]=[{"id":x.get("id"),"category":x.get("category"),"body":x.get("body"),"keyword":x.get("keyword"),"body_only":x.get("body_only"),"markets":x.get("markets")} for x in data.get("items",[]) if x.get("article_format")=="bitcoin_two_sentence_summary"]
            except ValueError:
                out["prefix"]=raw[:250]
                out["bitcoin_loader"]= "bitcoin_two_sentence_summary" in raw
            print("PUBLIC_API="+json.dumps(out,ensure_ascii=False),flush=True)
    except Exception as e: print("PUBLIC_ERROR="+json.dumps({"url":url,"error":type(e).__name__,"detail":str(e)[:150]}),flush=True)
p=pathlib.Path("/var/lib/gaemigtp-news/us-bitcoin-own-news-state.json")
if p.exists():
    d=json.loads(p.read_text()); print("BTC_STATE="+json.dumps({"last_checked":d.get("last_checked"),"count":len(d.get("items",[])),"attempt_counts":[v.get("count") for v in d.get("attempts",{}).values()],"dirty":d.get("dirty")}),flush=True)
