"""One private US popularity / ETF analysis test, no public writes or service changes."""
import datetime as dt, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.kr_popular_full10_test import (KST, MODEL, PROMPT, clean, stamp, sources,
                                            storage_environment, private_upload)
from backend.services.news_feed import fetch_stock_news
from backend.services.news_detail import read_selected_article_details
from backend.us_news_shared import news_item, merge_news, read_r2_json
from backend.us_popular_surge import profiles, session_day
from backend.analysis.news.catalog import canonical_us_news_name
from backend.us_market_ai import read_stored_market_news

RANK = json.loads("{\"rank_as_of\":\"2026-12-23T07:05:00+09:00\",\"items\":[{\"rank\":1,\"name\":\"미국 반도체 3배 디렉시온 ETF\",\"symbol\":\"SOXL\",\"exchange\":\"NY\",\"price\":38.61,\"change_pct\":-12.73,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":2,\"name\":\"엔비디아\",\"symbol\":\"NVDA\",\"exchange\":\"ND\",\"price\":135.6,\"change_pct\":-4.13,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":3,\"name\":\"SK하이닉스(ADR)\",\"symbol\":\"SKHY\",\"exchange\":\"ND\",\"price\":125.66,\"change_pct\":-4.35,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":4,\"name\":\"마이크론 테크놀로지\",\"symbol\":\"MU\",\"exchange\":\"ND\",\"price\":776.44,\"change_pct\":-2.94,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":5,\"name\":\"앤트로픽\",\"symbol\":\"ANT\",\"exchange\":\"ND\",\"price\":138.73,\"change_pct\":-6.58,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":6,\"name\":\"애플\",\"symbol\":\"AAPL\",\"exchange\":\"ND\",\"price\":342.15,\"change_pct\":0.04,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":7,\"name\":\"테슬라\",\"symbol\":\"TSLA\",\"exchange\":\"ND\",\"price\":392.94,\"change_pct\":0.36,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":8,\"name\":\"아이온큐\",\"symbol\":\"IONQ\",\"exchange\":\"NY\",\"price\":32.88,\"change_pct\":-9.25,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":9,\"name\":\"스페이스X\",\"symbol\":\"SPCX\",\"exchange\":\"ND\",\"price\":151.35,\"change_pct\":-0.28,\"quote_at\":\"2026-12-23T07:05:00+09:00\"},{\"rank\":10,\"name\":\"QQQ 레버리지 3배 프로셰어즈 ETF\",\"symbol\":\"TQQQ\",\"exchange\":\"ND\",\"price\":52.35,\"change_pct\":-3.4,\"quote_at\":\"2026-12-23T07:05:00+09:00\"}]}")
key="private/broadcast-popular/us-why-top10-20261223-0705-test.json"
started=dt.datetime.now(KST)
observed=stamp(RANK["rank_as_of"])
assert len(RANK["items"])==10 and [x["rank"] for x in RANK["items"]]==list(range(1,11))
assert observed and observed.date()==started.date()
assert MODEL=="openai/gpt-oss-120b"
stocks=RANK["items"]
by_symbol={x["symbol"]:x for x in stocks}
etfs={x["ticker"]:x for x in json.loads(Path("/opt/gaemigtp-news/app/backend/data/us/etf_profiles.json").read_text())["items"]}
storage_environment()
known=profiles(read_r2_json,session_day(observed))
report={"mode":"private_us_popular_test","rank_as_of":RANK["rank_as_of"],"started_at":started.isoformat(),"model":MODEL,"calls":0,"total_tokens":0,"completed":False,
        "rows":[{"rank":x["rank"],"ticker":x["symbol"],"name":x["name"],"change_pct":x["change_pct"],"status":"waiting"} for x in stocks]}
def checkpoint():
    report["updated_at"]=dt.datetime.now(KST).isoformat()
    private_upload(report,key)
checkpoint()

def name_for(row):
    symbol=row["symbol"]
    name=row["name"]
    if symbol=="SKHY":
        # The ADR belongs to the same company. Never use the domestic price as its US return.
        return "SK하이닉스"
    return canonical_us_news_name(name,symbol=symbol)

def collect_one(row):
    try:
        now=dt.datetime.now(KST)
        raw=fetch_stock_news(name_for(row),market="미국",limit=50,raise_on_error=True) or []
        normalized=[a for a in (news_item(r,now) for r in raw) if a]
        return row["symbol"],{"fetched":len(raw),"papers":sources(merge_news([],normalized,now),now,limit=6)}
    except Exception as exc:
        return row["symbol"],{"fetched":0,"papers":[],"error":type(exc).__name__}

# Reuse stock articles already collected; the shared AMD member is one additional source lookup, not an AI analysis.
queries=[r for r in stocks if r["symbol"] not in etfs]
if "AMD" not in by_symbol:
    queries.append({"symbol":"AMD","name":"AMD"})
with ThreadPoolExecutor(max_workers=2) as pool:
    collected=dict(pool.map(collect_one,queries))
markets={}
for asset in ("sox","nasdaq"):
    try:
        raw=read_stored_market_news(asset)
        markets[asset]=sources(raw,dt.datetime.now(KST),limit=6)
    except Exception:
        markets[asset]=[]
print("US_WHY_COLLECTION="+json.dumps({"stocks":{k:{"fetched":v["fetched"],"usable":len(v["papers"]),"error":v.get("error")} for k,v in collected.items()},"market_counts":{k:len(v) for k,v in markets.items()}},ensure_ascii=False),flush=True)

body_cache={}
def enrich(papers):
    missing=[p for p in papers if p["url"] not in body_cache]
    try:
        details=read_selected_article_details(missing,limit=len(missing),with_sources=True,skip_links=True) if missing else []
        for p,d in zip(missing,details):
            body=clean(d.get("text")) if isinstance(d,dict) else ""
            body_cache[p["url"]]=body[:1200] if len(body)>=300 else ""
    except Exception:
        pass
    result=[]
    for p in papers:
        body=body_cache.get(p["url"])
        result.append({**p,"body":body or p["body"],"body_enriched":bool(body)})
    return result

def choose(row):
    symbol=row["symbol"]
    if symbol not in etfs:
        return [dict(p,related_ticker=symbol) for p in collected[symbol]["papers"]],None
    e=etfs[symbol]
    market="sox" if symbol in {"SOXL","SOXS","SOXX"} else "nasdaq"
    # Market sources are sector/market context only. The Philadelphia SOX or Nasdaq Composite is NOT
    # asserted to be the exact ETF benchmark. The ETF's actual tracked index is supplied separately.
    top=e.get("constituents",[])[:5]
    members=[]
    for m in top:
        sym=m["ticker"]
        actual=by_symbol.get(sym)
        members.append({**m,**({"observed_change_pct":actual["change_pct"]} if actual else {})})
    candidates=[]
    for m in members:
        sym=m["ticker"]
        papers=(collected.get(sym) or {}).get("papers",[])
        if papers:
            move=abs(m.get("observed_change_pct",0))*float(m.get("weight_pct") or 0)
            candidates.append((move,sym,papers[0]))
    combined=[dict(p,related_ticker=None,kind="시장·업종 보도") for p in markets[market][:3]]
    combined += [dict(p,related_ticker=sym,kind="구성종목 보도") for _,sym,p in sorted(candidates,key=lambda p:p[0],reverse=True)[:3]]
    combined += [dict(p,related_ticker=None,kind="시장·업종 보도") for p in markets[market][3:]]
    out=[]; seen=set()
    for p in combined:
        if p["url"] not in seen:
            seen.add(p["url"]);out.append(p)
        if len(out)==6:break
    return out,{"ticker":symbol,"tracks":e["tracks"],"leverage":e["leverage"],"constituent_basis":e["constituent_basis"],"constituents_as_of":e["constituents_as_of"],"constituents":members}

ETF_PROMPT = """\nETF라면 상품의 추종 지수와 일일 레버리지/인버스 방향, 기사에 나타난 시장·업종 및 주요 구성종목 이슈를 함께 설명해. 시장·업종 기사가 실제 추종 지수와 동일하다고 단정하지 마. 기사나 동일 시점 시세가 확인되지 않은 구성종목의 움직임 또는 기여도는 지어내지 마. 구성종목이 실제 펀드 편입인지 추종 지수의 구성인지 구분해. 근거가 있는 관련 주요 구성종목 티커는 related_tickers에 적어. 본문은 시장과 ETF의 관계가 이해되게 두 문장으로 쓰고 키워드는 핵심 원인과 관측된 ETF 방향을 한 문구로 써. 등록된 소개글은 별도이므로 반복하지 마."""
base_prompt=PROMPT+"\n미국 현지 거래일 2026-12-22의 관측시점으로 분석해. 현재 주가 방향은 입력한 실제 미국 종목 또는 ETF의 방향이며 다른 시장의 등락과 혼동하지 마. 기사 시각과 내용을 함께 읽고 실제 원인을 설명해. JSON 형태: {kind: news 또는 skip, headline_keyword, lines: 두 문장 배열, source_ids: 기사 번호 배열, related_tickers: ETF 관련 티커 배열(있을 때)}."
last_call=None
for row,result in zip(stocks,report["rows"]):
    if report["total_tokens"]>=55000:
        result["status"]="budget_stop"; checkpoint(); continue
    try:
        papers,etf=choose(row)
        papers=[dict(p,id=i+1) for i,p in enumerate(enrich(papers))]
        result["company_intro"]=(known.get(row["symbol"]) or {}).get("intro","")
        if etf:
            result["etf"]=etf
        result["input_sources"]=[{k:p[k] for k in ("id","title","at","url","kind","related_ticker","body_enriched")} for p in papers]
        result["collected"]=(collected.get(row["symbol"]) or {}).get("fetched",len(papers))
        if not papers:
            result["status"]="no_collected_news";checkpoint();continue
        if last_call is not None:
            delay=65-(time.monotonic()-last_call)
            if delay>0:time.sleep(delay)
        context={"name":row["name"] if not etf else row["symbol"],"ticker":row["symbol"],
                 "direction":"상승" if row["change_pct"]>0 else "하락" if row["change_pct"]<0 else "보합",
                 "observed_at":RANK["rank_as_of"],
                 "sources":[{k:v for k,v in p.items() if k not in {"url","body_enriched"}} for p in papers]}
        if etf:context["etf"]=etf;context["observed_change_pct"]=row["change_pct"]
        payload={"model":MODEL,"temperature":0.2,"reasoning_effort":"low","max_completion_tokens":900,
                 "response_format":{"type":"json_object"},"messages":[{"role":"system","content":base_prompt+(ETF_PROMPT if etf else "")},{"role":"user","content":json.dumps(context,ensure_ascii=False)}]}
        result["status"]="calling";result["called_at"]=dt.datetime.now(KST).isoformat();report["calls"]+=1;checkpoint()
        req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),
             headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"],"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
        last_call=time.monotonic()
        with urllib.request.urlopen(req,timeout=40) as response:
            raw=json.load(response)
            remaining=response.headers.get("x-ratelimit-remaining-requests","")
        usage=(raw.get("usage") or {}).get("total_tokens") or 0
        result["tokens"]=usage;report["total_tokens"]+=usage
        result["remaining_requests"]=int(remaining) if remaining.isdecimal() else None
        if raw["choices"][0].get("finish_reason")!="stop":
            result["status"]="groq_incomplete"
        else:
            reply=json.loads(raw["choices"][0]["message"]["content"])
            result["reply"]=reply
            ids=reply.get("source_ids") if isinstance(reply,dict) else []
            result["selected_sources"]=[p for p in result["input_sources"] if isinstance(ids,list) and p["id"] in ids]
            result["status"]="model_skip" if reply.get("kind")=="skip" else "raw_response"
        checkpoint()
        print("US_WHY_ROW="+json.dumps({"rank":row["rank"],"ticker":row["symbol"],"status":result["status"],"tokens":usage},ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as e:
        result["status"]="http_"+str(e.code);checkpoint()
        if e.code in (401,403,429):
            report["stopped"]=result["status"]
            for rest in report["rows"][row["rank"]:]:rest["status"]="not_called_after_provider_stop"
            break
    except Exception as e:
        result["status"]="error_"+type(e).__name__;checkpoint()
report["completed"]=True
checkpoint()
print("US_WHY_TEST_RESULT="+json.dumps({"key":key,"calls":report["calls"],"total_tokens":report["total_tokens"],"statuses":{x["ticker"]:x["status"] for x in report["rows"]}},ensure_ascii=False),flush=True)
