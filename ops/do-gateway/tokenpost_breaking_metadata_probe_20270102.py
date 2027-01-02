"""Read-only compare actual TradingView list metadata with public TokenPost breaking list."""
import sys,json,urllib.request,urllib.error,re
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
rows=tv("",{"provider":"tokenpost","lang":"ko","paginate":"true","limit":30}).get("items",[])
for row in rows[:12]:
 print("TOKENPOST_LABEL="+json.dumps({"title":row.get("title"),"keys":list(row),"labels":{k:v for k,v in row.items() if k.lower() in {"urgency","category","type","tags","isbreaking","breaking","storytype","priority","source","articlecategory"}},"path":row.get("storyPath")},ensure_ascii=False),flush=True)
try:
 req=urllib.request.Request("https://www.tokenpost.kr/news/breaking",headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"text/html"})
 with urllib.request.urlopen(req,timeout=12) as res:html=res.read(2000000).decode("utf-8","replace");status=res.status
 print("TOKENPOST_BREAKINGPAGE="+json.dumps({"http":status,"bytes":len(html),"hits":sum(row.get("title","") in html for row in rows[:30] if row.get("title")),"has_label":"속보" in html},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:print("TOKENPOST_BREAKINGPAGE="+json.dumps({"http":e.code}),flush=True)
except Exception as e:print("TOKENPOST_BREAKINGPAGE="+json.dumps({"error":type(e).__name__}),flush=True)
