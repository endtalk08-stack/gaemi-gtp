"""Check publisher-provided article URLs for source breaking versus general article category."""
import sys,json,urllib.parse,collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
rows=tv("",{"provider":"tokenpost","lang":"ko","paginate":"true","limit":100}).get("items",[])
for row in rows[:25]:
 link=row.get("link")
 print("TOKENPOST_LINK="+json.dumps({"title":row.get("title"),"link":link,"urgency":row.get("urgency")},ensure_ascii=False),flush=True)
print("TOKENPOST_URGENCY="+json.dumps(dict(collections.Counter(str(r.get("urgency")) for r in rows)),ensure_ascii=False),flush=True)
