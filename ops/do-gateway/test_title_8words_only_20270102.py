"""Read-only single-article test using each production prompt, title instruction only changed."""
import sys,sqlite3,json,re,urllib.request,urllib.error,os
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_alpaca_private as a, us_reuters_weekend as r
RULE="제목은 8어절 이하로 작성한다."
def norm(t):return re.sub(r"[\W_]+","",str(t)).casefold()
def emit(v):print("HEADLINE_8WORDS="+json.dumps(v,ensure_ascii=False),flush=True)
def test(label,mod,path,eff,wanted):
    db=sqlite3.connect("file:"+str(path)+"?mode=ro",uri=True)
    rows=db.execute("SELECT title,input,result FROM news WHERE result IS NOT NULL AND status='private_ready' ORDER BY analyzed_at DESC LIMIT 80").fetchall();db.close()
    for match in wanted:
        row=next(((t,json.loads(raw),json.loads(out)) for t,raw,out in rows if match.lower() in t.lower() and len(json.loads(raw).get("body",""))>=100),None)
        if not row:emit({"provider":label,"match":match,"error":"missing_sample"});continue
        t,src,old=row;orig=src.get("headline") or t
        inp={k:v for k,v in src.items() if not k.startswith("_") and k!="provider_tickers"};inp["id"]=1
        modified=mod.PROMPT+" "+RULE
        if label=="Reuters":
            pair=r.classify_reuters(inp)
            if pair and pair[0]=="시장":inp["source_market_category"]=pair[1]
        if modified==mod.PROMPT:raise RuntimeError("rule_not_integrated")
        _,instruction=a.taxonomy_prompt([inp])
        payload={"model":mod.MODEL,"messages":[{"role":"system","content":modified+instruction},{"role":"user","content":json.dumps([inp],ensure_ascii=False)}],"max_completion_tokens":a.MAX_OUTPUT,"temperature":0.2,"reasoning_effort":eff,"response_format":{"type":"json_object"},"stream":False}
        req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"],"Content-Type":"application/json","User-Agent":a.UA},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=30) as res:out=json.load(res)
            ch=out["choices"][0]
            if ch["finish_reason"]!="stop":raise RuntimeError("incomplete_output")
            item=json.loads(ch["message"]["content"])["items"][0];new=item.get("title","")
            emit({"provider":label,"model":mod.MODEL,"original_title":orig,"existing_title":old.get("title"),"new_title":new,"word_count":len(new.split()),"same":norm(new)==norm(orig),"keyword":item.get("keyword"),"publish":item.get("publish"),"id":item.get("id"),"body_evidence":src["body"][:550],"tokens":out.get("usage",{}).get("total_tokens")})
        except urllib.error.HTTPError as e:emit({"provider":label,"match":match,"error":"HTTP "+str(e.code)});break
        except Exception as e:emit({"provider":label,"match":match,"error":type(e).__name__+":"+str(e)[:120]})
test("Reuters",r,r.DB,"low",["2026년 마감하며","S&P 500 지수","사이버보안 관련"])
test("Alpaca",a,a.ROOT/"pilot.sqlite3","none",["Refined Copper","Cisco Systems","US AI Chip Export"])
print("PRODUCTION_WRITE=NONE",flush=True)
