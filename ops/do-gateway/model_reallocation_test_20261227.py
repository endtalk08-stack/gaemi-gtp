"""Private production-model smoke test; never exports public news."""
import sys, datetime as dt, json, sqlite3, time
from collections import Counter
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_market_ai as m, us_reuters_weekend as r
from backend import us_alpaca_private as p, kr_popular_full10_test as kr
from backend.us_news_shared import read_r2_json
from backend.services.news_detail import read_selected_article_details
kr.storage_environment()
report={}
try:
    old=read_r2_json("news/ai/us/KRMARKET.json")
    snap=next(x for x in old["items"] if x["asset"]=="kosdaq")
    rows=snap["sources"][:3]
    details=read_selected_article_details(rows,limit=len(rows),with_sources=True,skip_links=True)
    articles=[]
    for s,d in zip(rows,details or []):
        body=str(d.get("text","")).strip() if isinstance(d,dict) else ""
        if not body:continue
        articles.append({**s,"body":body,"_published":dt.datetime.fromisoformat(s["published_at"].replace("Z","+00:00"))})
    if not articles:raise RuntimeError("no_body")
    quote={"change_pct":snap["change_pct"]}
    msg=m.build_user_message("kosdaq",{"kosdaq":quote},articles)
    m.MODEL="openai/gpt-oss-120b"
    result,tokens=m.call_groq(msg,system_prompt=m.US_FREE_PROMPT)
    report["market"]={"model":m.MODEL,"tokens":tokens,"sources":len(articles),"status":"ok" if not m.validate(result,len(articles),free_lines=True) and m.polite(result) else "invalid","result":result}
except Exception as e:report["market"]={"status":"error","error":str(e)[:180]}
try:
    with sqlite3.connect("file:"+str(r.DB)+"?mode=ro",uri=True) as source:
        candidates=source.execute("SELECT id,input,title FROM news WHERE input IS NOT NULL ORDER BY recorded DESC LIMIT 100").fetchall()
    ident,raw,title=next((i,j,k) for i,j,k in candidates if json.loads(j).get("body"))
    with p.connect_db(":memory:") as db,p.connect_db(r.QUOTA_DB) as quota:
        now=time.time()
        db.execute("INSERT INTO news(id,created,title,status,input,recorded) VALUES(?,?,?,?,?,?)",(ident,now,title,"queued",raw,now));db.commit()
        r.process(db,quota,p.first("GROQ_API_KEY"),Counter())
        status,result=db.execute("SELECT status,result FROM news").fetchone()
        count,charged=quota.execute(f"SELECT count(*),coalesce(sum({p.CHARGED_TOKENS}),0) FROM usage WHERE at>?",(now-5,)).fetchone()
        report["reuters"]={"model":r.MODEL,"status":status,"tokens":charged,"calls":count,"title":title,"body_chars":len(json.loads(raw)["body"]),"result":json.loads(result) if result else None}
except Exception as e:report["reuters"]={"status":"error","error":str(e)[:180]}
kr.private_upload(report,"private/broadcast-popular/market-reuters-model-reallocation-test-20261227.json")
for k,v in report.items():print("REAL_MODEL_TEST="+json.dumps({"workflow":k,**{a:b for a,b in v.items() if a!="result"}},ensure_ascii=False),flush=True)
