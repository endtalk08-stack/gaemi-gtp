"""Display exact API-returned preview text for two user-selected Reuters articles, no AI."""
import json,sys,urllib.parse,urllib.request
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
from backend.us_reuters_own_news import text_of
for ident in ("tag:reuters.com,2026:newsml_L4N480083:0","tag:reuters.com,2026:newsml_L4N480074:0"):
 req=urllib.request.Request("https://api.tradingviewapi.com/api/news/"+urllib.parse.quote(ident,safe=""),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
 with urllib.request.urlopen(req,timeout=20) as r:raw=json.load(r)
 d=raw.get("data") or {}
 print("RAW_PREVIEW="+json.dumps({"id":ident,"title":d.get("title"),"permission":d.get("permission"),"shortDescription":d.get("shortDescription"),"ast_text":text_of(d.get("astDescription")),"astDescription":d.get("astDescription")},ensure_ascii=False),flush=True)
