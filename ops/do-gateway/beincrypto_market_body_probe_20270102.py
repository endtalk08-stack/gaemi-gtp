"""Read-only verification of full source body, category and links for Korean BeInCrypto."""
import sys,json,time,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv,clean_body,classify_reuters,symbols
now=time.time()
rows=tv("",{"provider":"beincrypto","lang":"ko","paginate":"true","limit":100}).get("items",[])
for row in rows:
    if (row.get("provider") or {}).get("id")!="beincrypto" or not now-86400 <= (row.get("published") or 0) <= now+300:continue
    try:
        d=tv("/"+urllib.parse.quote(row["id"],safe=""));body=clean_body(d.get("astDescription"))
        pair=classify_reuters({"headline":row["title"],"body":body})
        print("BEIN_BODY="+json.dumps({"title":row["title"],"body_len":len(body),"category":pair,"symbols":symbols(row),"link":bool(row.get("storyPath")),"detail_matches":d.get("id")==row["id"],"provider":(row.get("provider") or {}).get("id")},ensure_ascii=False),flush=True)
    except Exception as e:print("BEIN_BODY="+json.dumps({"title":row.get("title"),"error":type(e).__name__},ensure_ascii=False),flush=True)
