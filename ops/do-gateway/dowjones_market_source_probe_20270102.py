"""Read-only DJ Newswires market coverage. Two lists and at most two article-detail calls."""
import sys,json,time,datetime as dt,urllib.parse,urllib.error,re
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv,clean_body
now=time.time()
def stamp(x):return dt.datetime.fromtimestamp(x,dt.timezone(dt.timedelta(hours=9))).isoformat() if isinstance(x,(int,float)) else None
def out(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
seen={}
pattern=re.compile(r"이란|유가|원유|금리|국채|환율|증시|\bIran\b|\boil\b|\bcrude\b|\bbond\b|\btreasury\b|\bmarket\b|\bfed\b|\brate\b",re.I)
for lang in ("ko","en"):
    try:
        rows=[r for r in tv("",{"provider":"dow-jones","lang":lang,"paginate":"true","limit":200}).get("items",[]) if isinstance(r,dict) and (r.get("provider") or {}).get("id")=="dow-jones"]
        rows.sort(key=lambda r:r.get("published") or 0,reverse=True)
        fresh=[r for r in rows if isinstance(r.get("published"),(int,float)) and now-86400<r["published"]<=now+300]
        matching=[r for r in fresh if pattern.search(str(r.get("title","")))]
        for r in matching:seen.setdefault(r.get("id"),r)
        out("DJ_"+lang,{"count":len(rows),"fresh24h":len(fresh),"fresh6h":sum(r["published"]>now-21600 for r in fresh),"newest":stamp(rows[0].get("published")) if rows else None,"market_examples":[{"title":r.get("title"),"at":stamp(r.get("published"))} for r in matching[:8]],"recent_examples":[{"title":r.get("title"),"at":stamp(r.get("published"))} for r in fresh[:3]]})
    except urllib.error.HTTPError as e:out("DJ_"+lang,{"http":e.code})
    except Exception as e:out("DJ_"+lang,{"error":type(e).__name__})
for row in list(seen.values())[:2]:
    try:
        detail=tv("/"+urllib.parse.quote(row["id"],safe=""));body=clean_body(detail.get("astDescription"));out("DJ_DETAIL",{"title":row.get("title"),"at":stamp(row.get("published")),"body_len":len(body),"source_url_exists":bool(row.get("storyPath"))})
    except Exception as e:out("DJ_DETAIL",{"error":type(e).__name__})
