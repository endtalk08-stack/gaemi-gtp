"""Controlled read-only classification test for four existing news AI workflows.

At most three Groq calls (one per workflow, at least 70s apart) and one Gemini.
No application, DB, news feed, quota state, or systemd changes. No new sources.
"""
import copy
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode = True
APP=Path("/opt/gaemigtp-news/app")
sys.path.insert(0,str(APP))
from backend import us_market_ai as market, us_fed_own_news as fed
from backend import us_bitcoin_own_news as btc, us_macro_news as wire, us_econ_calendar as econ
from backend.us_news_shared import read_r2_json
NOW=dt.datetime.now(dt.timezone.utc)
TAX=json.loads((APP/"backend/data/sector_theme.json").read_text(encoding="utf-8"))
assert len(TAX["sectors"])==34 and len(TAX["themes"])==359
SECTORS={s["label"]:s["id"] for s in TAX["sectors"]}
THEMES={}
for t in TAX["themes"]:
    for name in [t["id"],t["label"],*t.get("aliases",[])]:
        THEMES.setdefault(name.strip().casefold(),set()).add(t["id"])
FIELDS=("related_sectors","related_themes","candidate_themes")
ADD=("\n기존 뉴스 작성 규칙은 그대로 유지한다. JSON 출력 필드에 관한 제한만 예외로, 기존 결과와 별도로 "
     "related_sectors(산업명 배열), related_themes(테마명 배열), candidate_themes(새 테마 후보 배열)을 추가한다. "
     "기사의 실제 사건·사업·정책에 직접 근거가 있는 산업과 구체적 테마만 분류한다. 금리·지수나 일반 외교 발언, 배당 등만 있는 경우 섹터·테마를 억지로 붙이지 않고 빈 배열로 둔다. "
     "산업 후보="+"|".join(SECTORS)+"\n"
     "테마는 원문에서 확인되는 구체적 명칭을 자유롭게 제안한다. 확실하지 않은 것은 제외한다. 제목·본문·핵심 키워드 및 기존 발행 판단은 변경하지 않는다.")
def emit(label,result):
    print("TAXONOMY_TEST="+json.dumps({"workflow":label,**result},ensure_ascii=False),flush=True)
def safe_error(exc):
    return type(exc).__name__ + (":HTTP_"+str(exc.code) if isinstance(exc,urllib.error.HTTPError) else "")
def tags(row):
    def get(k):return [x.strip() for x in row.get(k,[]) if isinstance(x,str) and x.strip()] if isinstance(row.get(k),list) else []
    s=list(dict.fromkeys(SECTORS[x] for x in get("related_sectors") if x in SECTORS))
    known=[];pending=[]
    for label in get("related_themes")+get("candidate_themes"):
        ids=THEMES.get(label.casefold(),set())
        if len(ids)==1:
            i=next(iter(ids))
            if i not in known:known.append(i)
        elif label not in pending:pending.append(label)
    return {"all_extra_arrays":all(isinstance(row.get(k),list) for k in FIELDS),"sector_labels":get("related_sectors"),"sector_ids":s,
            "theme_labels":get("related_themes"),"theme_ids":known,"pending_theme_labels":pending,
            "unknown_sector_labels":[x for x in get("related_sectors") if x not in SECTORS]}
def add_schema(schema,items=False):
    schema=copy.deepcopy(schema)
    root=schema["schema"]["properties"]["items"]["items"] if items else schema["schema"]
    for k in FIELDS:
        root["properties"][k]={"type":"array","items":{"type":"string"}}
        root["required"].append(k)
    return schema
def read_json(path):
    try:return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError):return {}
def getrows(o,key="items"):return o.get(key,[]) if isinstance(o,dict) and isinstance(o.get(key),list) else []
def old_fields(row,names):return {k:row.get(k) for k in names}
def auto_audit():
    cal=read_json(econ.STATE_PATH)
    rows=getrows(cal,"news")
    counts=Counter(str(r.get("category") or "") for r in rows if isinstance(r,dict) and r.get("article_format")!="fed_two_sentence_summary")
    stocks=[r for r in rows if isinstance(r,dict) and r.get("tickers") and r.get("article_format")!="fed_two_sentence_summary"]
    rank=read_json("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json")
    ranked=getrows(rank)
    sector_fields=("sector","industry","sector_id","industry_id","industry_name","sector_name")
    coverage=sum(any(x.get(k) for k in sector_fields) for x in ranked if isinstance(x,dict))
    emit("automatic",{"status":"checked","category_counts":dict(counts),"stock_articles_with_ticker":len(stocks),
         "rank_rows":len(ranked),"rank_rows_with_industry_metadata":coverage,
         "required":"company-to-sector mapping; no inferred themes from dividends/earnings alone; macro-only empty",
         "sample_stock_articles":[{"category":x.get("category"),"title":x.get("title"),"tickers":x.get("tickers")} for x in stocks[:3]]})
def wire_test():
    state=wire.read_state();q=wire._gemini_quota(copy.deepcopy(state),NOW)
    rows=[r for r in getrows(state) if isinstance(r,dict) and r.get("source")=="FinancialJuice" and r.get("title_en") and r.get("title")]
    picked=[]
    patterns=[r"semiconductor|chip|export controls|tariff|trade",r"oil|gas|energy|nuclear|pipeline",r"autonom|tesla|cyber|AI\b|artificial intelligence",r"fed|rate|inflation|central bank",r"president|prime minister|election"]
    for pat in patterns:
        row=next((r for r in rows if r not in picked and re.search(pat,r["title_en"],re.I)),None)
        if row:picked.append(row)
    for r in rows:
        if len(picked)>=4:break
        if r not in picked:picked.append(r)
    picked=picked[:4]
    if not picked:
        return emit("wire",{"status":"skipped","reason":"no_saved_headlines"})
    # Capture the exact current production prompt with a fake provider and temporary state.
    capture=[]
    orig=wire._gemini_generate
    def fake(prompt,**kwargs):
        capture.append(prompt)
        return json.dumps({"items":[{"id":r["id"],"title":r["title"],"headline_keyword":r.get("headline_keyword","")} for r in picked]},ensure_ascii=False),100,120
    try:
        wire._gemini_generate=fake
        with tempfile.TemporaryDirectory() as temp:
            wire.generate_gemini_wire_keywords(picked,state={},now=NOW,state_path=Path(temp)/"state.json",api_key="not-a-real-key",translate_titles=True)
    finally:wire._gemini_generate=orig
    assert len(capture)==1
    prefix,sep,rest=capture[0].partition("입력=")
    assert sep
    prompt=prefix+ADD+"\n입력="+rest
    estimated=wire._estimate_gemini_tokens(prompt)+wire.GEMINI_MAX_OUTPUT_TOKENS
    gate={"requests":q["requests"],"tokens":q["tokens"],"disabled":bool(q.get("disabled")),"disabled_reason":q.get("disabled_reason"),"estimated_test":estimated}
    recent=[t for t in q["request_times"] if 0<=NOW.timestamp()-float(t)<60]
    if q.get("disabled") or q["requests"]+5>=wire.GEMINI_DAILY_REQUEST_LIMIT or q["tokens"]+estimated+5000>=wire.GEMINI_DAILY_TOKEN_LIMIT or len(recent)>=wire.GEMINI_RPM_LIMIT-2:
        return emit("wire",{"status":"quota_guard","budget":gate,"samples":len(picked)})
    key=os.environ.get("GEMINI_API_KEY","").strip()
    if not key:
        return emit("wire",{"status":"skipped","reason":"key_not_available_in_test_environment","samples":len(picked),"budget":gate})
    output,input_tokens,total_tokens=wire._gemini_generate(prompt,api_key=key)
    result=json.loads(output)
    entries=result.get("items",[]) if isinstance(result,dict) else result
    byid={str(r.get("id")):r for r in entries if isinstance(r,dict)}
    parsed=wire._parse_gemini_wire_output(output,{str(r["id"]) for r in picked})
    comparisons=[]
    for r in picked:
        row=byid.get(str(r["id"]),{})
        comparisons.append({"input_title":r["title_en"],"before":old_fields(r,("title","headline_keyword")),"after":old_fields(row,("title","headline_keyword")),
                            "existing_parser_ok":str(r["id"]) in parsed,**tags(row)})
    emit("wire",{"status":"tested","model":wire.GEMINI_MODEL,"samples":comparisons,"usage":{"input_tokens":input_tokens,"total_tokens":total_tokens},"budget":gate,"provider_calls":1})
def market_input():
    saved=read_json(market.DRY_OUTPUT)
    rs=[r for r in getrows(saved,"results") if isinstance(r,dict) and r.get("status")=="ok" and r.get("user_message") and r.get("quote")]
    rs.sort(key=lambda r:(r.get("asset") not in ("sox","nasdaq","sp500"),len(r.get("user_message",""))))
    for r in rs:
        msg=r.get("user_message","")
        if len(msg.encode())<=12500:
            return msg,r["asset"],r["quote"],len(r.get("headlines",[])),old_fields(r,("keywords","lines","source_ids")),"saved_exact_input",saved.get("generated_at")
    # No new searching: reconstruct a case using exact stored published sources and direction.
    data=read_r2_json(market.MARKET_KEY)
    rs=[r for r in getrows(data) if r.get("status")=="ok" and r.get("asset") in market.ASSETS and r.get("sources")]
    rs.sort(key=lambda r:r.get("asset") not in ("sox","nasdaq","sp500"))
    for r in rs:
        a=r["asset"];v=r.get("change") if market.ASSETS[a].get("unit")=="%p" else r.get("change_pct")
        if not isinstance(v,(int,float)):continue
        stored={s.get("url"):s for s in market.read_stored_market_news(a)}
        heads=[]
        for src in r.get("sources",[])[:4]:
            stamp=market.KST.localize(dt.datetime.now()) if False else dt.datetime.fromisoformat(str(src.get("published_at") or data.get("generated_at")).replace("Z","+00:00"))
            item=stored.get(src.get("url"),{})
            if not src.get("title"):continue
            heads.append({"title":src["title"],"_published":stamp,"source":"네이버","description":item.get("description","")})
        if not heads:continue
        quote={"change_pct":r.get("change_pct"),"change":r.get("change")}
        return market.build_user_message(a,{a:quote},heads),a,quote,len(heads),old_fields(r,("keywords","lines")),"published_cited_sources_only",data.get("generated_at")
    raise ValueError("no_saved_market_input")
def groq(payload):
    key=os.environ.get("GROQ_API_KEY","").strip()
    if not key:raise ValueError("missing_groq_key")
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),
       headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    with urllib.request.urlopen(req,timeout=65) as resp:
        reply=json.load(resp)
        requests=resp.headers.get("x-ratelimit-remaining-requests")
    choice=reply["choices"][0]
    if choice.get("finish_reason")!="stop":raise ValueError("incomplete_response")
    return json.loads(choice["message"]["content"]),reply.get("usage",{}),requests
def payload(model,prompt,msg,schema,max_tokens):
    return {"model":model,"temperature":0.2,"reasoning_effort":"low","max_completion_tokens":max_tokens,
        "response_format":({"type":"json_schema","json_schema":schema} if schema else {"type":"json_object"}),
        "messages":[{"role":"system","content":prompt},{"role":"user","content":msg}]}
def market_test():
    msg,asset,quote,n,old,kind,day=market_input()
    p=payload(market.MODEL,market.SYSTEM_PROMPT+ADD,msg,add_schema(market.RESPONSE_SCHEMA),1500)
    out,usage,remaining=groq(p)
    no_reason=out.get("keywords")==[] and out.get("lines")==[] and out.get("source_ids")==[]
    validation=[] if no_reason else market.validate(out,n)
    text_ok=(no_reason or (not validation and market.polite(out) and not market.percent_off(asset,quote,out)))
    emit("market",{"status":"tested","model":market.MODEL,"asset":asset,"input_kind":kind,"source_date":day,"source_count":n,
        "before":old,"after":old_fields(out,("keywords","lines","source_ids")),"existing_validator_ok":text_ok,"validation_problems":validation,"no_reason":no_reason,**tags(out),"usage":usage,"provider_calls":1})
    return remaining
def bitcoin_test():
    state=btc.read_state(btc.STATE_PATH);saved=getrows(state)
    # Fetch one already-used RSS source read-only; select previously published rows if available.
    rss=btc.parse_feed(btc.fetch_feed(),dt.datetime.now(dt.timezone.utc))
    byid={r.get("id"):r for r in saved}
    selected=[r for r in rss if r["id"] in byid][:2]
    source_kind="existing_published_rss"
    if not selected:
        selected=rss[:2];source_kind="existing_source_unpublished_sample"
    if not selected:raise ValueError("no_bitcoin_sample")
    msg=json.dumps({"items":[{"id":i+1,"title":r["title"],"body":r["body"]} for i,r in enumerate(selected)]},ensure_ascii=False)
    p=payload(btc.MODEL,btc.PROMPT+ADD,msg,add_schema(btc.SCHEMA,True),2200)
    out,usage,remaining=groq(p)
    by={r["id"]:r for r in out.get("items",[]) if isinstance(r,dict) and r.get("id")}
    cmp=[]
    for i,r in enumerate(selected,1):
        row=by.get(i,{});prior=byid.get(r["id"],{})
        cmp.append({"input_title":r["title"],"before":old_fields(prior,("summary","keyword")),"after":old_fields(row,("lines","keyword")),
                    "existing_validator_ok":bool(btc.build_item(r,row,NOW)),**tags(row)})
    emit("bitcoin",{"status":"tested","model":btc.MODEL,"input_kind":source_kind,"samples":cmp,"usage":usage,"provider_calls":1})
    return remaining
def fed_test():
    cal=read_json(econ.STATE_PATH)
    saved=[r for r in getrows(cal,"news") if r.get("article_format")=="fed_two_sentence_summary" and r.get("source_url")]
    state=fed.read_state()
    urls=[r["source_url"] for r in saved if r["source_url"].endswith(".htm")]
    urls.extend(r["source_url"] for r in state.get("events",{}).values() if isinstance(r,dict) and r.get("source_url","").endswith(".htm"))
    urls=list(dict.fromkeys(urls+[fed.TEST_URL]))
    article=None
    for url in urls[:4]:
        try:
            a=fed.fetch_article(url)
            if 100<=len(a["body"])<=16000:
                article=a;break
        except Exception:continue
    if not article:
        raise ValueError("no_saved_fed_article_within_test_budget")
    prior=next((r for r in saved if r.get("source_url")==article["url"]),{})
    msg="공식 출처: "+article["url"]+"\n원문 제목: "+article.get("title","")+"\n원문:\n"+article["body"]
    p=payload(fed.MODEL,fed.SYSTEM_PROMPT+ADD,msg,None,1800)
    out,usage,remaining=groq(p)
    try:normalized=fed.normalize(out);valid=True
    except ValueError:normalized={};valid=False
    emit("fed",{"status":"tested","model":fed.MODEL,"source_url":article["url"],"source_title":article["title"],"body_chars":len(article["body"]),
        "before":old_fields(prior,("summary","keyword")),"after":old_fields(out,("lines","keyword")),
        "existing_validator_ok":valid,**tags(out),"usage":usage,"provider_calls":1})
    return remaining
def main():
    auto_audit()
    try:wire_test()
    except Exception as e:emit("wire",{"status":"error","reason":safe_error(e)})
    last=None;blocked=False
    for name,fn in (("market",market_test),("bitcoin",bitcoin_test),("fed",fed_test)):
        if blocked:
            emit(name,{"status":"skipped","reason":"shared_provider_guard"});continue
        if last is not None:
            time.sleep(max(0,70-(time.monotonic()-last)))
        last=time.monotonic()
        try:
            remaining=fn()
            if remaining is not None and int(remaining)<20:blocked=True
        except Exception as e:
            emit(name,{"status":"error","reason":safe_error(e)})
            if isinstance(e,urllib.error.HTTPError) and e.code in (401,403,429):blocked=True
    print("TAXONOMY_PILOT_END=NO_PRODUCTION_WRITE",flush=True)
if __name__=="__main__":main()
