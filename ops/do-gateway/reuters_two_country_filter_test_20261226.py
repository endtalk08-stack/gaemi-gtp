"""Read-only probe for combined US+KR market-country selection. No AI or writes."""
import sys,json,urllib.error,urllib.request,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
known_kr="tag:reuters.com,2026:newsml_L4N47Z0EV:0"
known_us="tag:reuters.com,2026:newsml_L4N47Z0WG:0"
base=[("provider","reuters"),("lang","ko"),("paginate","true"),("limit","200")]
for label,extra in [("comma",[("market_country","US,KR")]),("repeated",[("market_country","US"),("market_country","KR")])]:
    try:
        req=urllib.request.Request("https://api.tradingviewapi.com/api/news?"+urllib.parse.urlencode(base+extra),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
        with urllib.request.urlopen(req,timeout=25) as res:
            raw=json.load(res)
        d=raw.get("data") or {};rows=d.get("items") or []
        ids={x.get("id") for x in rows}
        print("COUNTRY_TEST="+json.dumps({"mode":label,"status":200,"count":len(rows),"success":raw.get("success"),"has_korea_close":known_kr in ids,"has_us_close":known_us in ids,"first_five":[x.get("title") for x in rows[:5]],"known_ids":[x for x in [known_kr,known_us] if x in ids]},ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as e:
        print("COUNTRY_TEST="+json.dumps({"mode":label,"status":e.code},ensure_ascii=False),flush=True)
    except Exception as e: print("COUNTRY_TEST="+json.dumps({"mode":label,"error":type(e).__name__}),flush=True)
