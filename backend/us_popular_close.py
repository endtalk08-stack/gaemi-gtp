"""US popularity close analysis. Separate from KR, Alpaca, TradingView and surge news."""
from __future__ import annotations
import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.us_macro_news import _load_wire_taxonomy, _wire_taxonomy_instruction, article_related_fields
from backend.kr_popular_full10_test import KST, MODEL, PROMPT, FEATURE_TITLE_PROMPT, clean, stamp, sources, storage_environment, private_upload, feature_article_lines, feature_article_title
from backend.us_news_shared import news_item, merge_news, read_r2_json, upload_json, us_trading_day
from backend.us_popular_surge import profiles, session_day
from backend.broadcast_us_popular import OBJECT_KEY as RANK_KEY, ANALYSIS_SLOTS, analysis_slot, slot_identity, snapshot_matches_slot

NY=ZoneInfo("America/New_York")
PUBLIC_KEY="news/stocks/us/POPULAROWN.json"
US_FEATURE_MOVE_PCT=5.0

def feature_move(rate):
    """US TOP20 analysis only; domestic and standalone price-alert rules stay unchanged."""
    return type(rate) in (int,float) and math.isfinite(rate) and abs(rate)>=US_FEATURE_MOVE_PCT

ETF_FILE=Path(__file__).resolve().parent/"data/us/etf_profiles.json"
SYMBOL=re.compile(r"[A-Z][A-Z0-9.\-]{0,14}")
MARKET_SOURCE={"SOXL":"sox","SOXS":"sox","SOXX":"sox","QQQ":"nasdaq","TQQQ":"nasdaq","SQQQ":"nasdaq","SPY":"sp500","SPXL":"sp500","DIA":"dow","GLD":"gold","IBIT":"btc","TLT":"us10y"}
# Other ETFs have their own news and actual constituent news, not a generic Nasdaq fallback.
ETF_PROMPT="""\nETF라면 실제 추종 지수·기초자산과 일일 레버리지/인버스 방향, 기사에 나타난 시장·업종 및 주요 구성종목 이슈를 함께 설명해. 시장·업종 기사가 실제 추종 지수와 동일하다고 단정하지 마. 기사 시각과 관측 시각의 등락률은 구분하고 기사에 없는 구성종목 움직임이나 기여도를 만들지 마. 신용등급 등 수치는 원문 그대로 적고 확인할 수 없으면 수치 대신 사건을 설명해. 구성종목이 실제 펀드 편입인지 추종 지수의 구성인지 구분해. 기사로 설명한 주요 구성종목 티커는 related_tickers에 적어. 본문은 시장과 ETF의 관계가 이해되도록 필요한 분량으로 구체적으로 쓰고 키워드는 핵심 원인과 관측된 ETF 방향을 한 문구로 써. 소개글은 별도이므로 반복하지 마."""
def select_rank(data,now,slot=None):
    if slot is not None and not snapshot_matches_slot(data,(now.astimezone(NY).date().isoformat(),slot)):
        raise ValueError("ranking_wrong_analysis_slot")
    at=stamp(data.get("rank_as_of"))
    rows=data.get("items",[])
    if not at or data.get("ok") is not True or data.get("market")!="us" or data.get("window")!="1m" or session_day(at)!=session_day(now) or not -30<=(now-at).total_seconds()<=180:
        raise ValueError("ranking_unavailable_or_stale")
    if [x.get("rank") for x in rows]!=list(range(1,21)) or len({x.get("symbol") for x in rows})!=20:
        raise ValueError("incomplete_top20")
    return at,rows
def optional(key,read=read_r2_json):
    try:return read(key)
    except urllib.error.HTTPError as e:
        if e.code==404:return None
        raise
def valid_text(x,maxlen):
    return isinstance(x,str) and bool(x.strip()) and len(x)<=maxlen
# The supplement test repeated the same credit rating on both sides of a downgrade.
# Preserve the raw model output in the private record. Remove only that logically
# redundant identical grade pair, not the event, other numbers, or either sentence.
RATING_PAIR=re.compile(r"(?<![A-Z])((?:AAA|AA|A|BBB|BB|B|CCC|CC|C|D)[+\-−‑–]?)\s*에서\s*((?:AAA|AA|A|BBB|BB|B|CCC|CC|C|D)[+\-−‑–]?)\s*(?:으?로)\s*(?=강등|하향|상향|낮췄|올렸)")
def same_grade_fix(sentence):
    def replace(m):
        def canonical(s):return s.translate(str.maketrans("−‑–","---"))
        return "" if canonical(m[1])==canonical(m[2]) else m[0]
    return RATING_PAIR.sub(replace,sentence)

# Only a percentage explicitly attributed to the analyzed ticker's current
# move is normalized. Unrelated companies, financial metrics and historical
# moves in source reports are untouched.
_MOVE=re.compile(r"(?P<num>[+\-−]?\d+(?:\.\d+)?)\s*%\s*(?P<move>급등|급락|상승|하락|반등|오름|내림)")
_HISTORICAL=re.compile(r"장\s*초반|개장\s*직후|보도\s*당시|기사\s*시점|전날|전일\s*장중|지난\s|작년|연초|연간")
_PRICE=re.compile(r"(\s*(?:해|하여|하며|한 뒤)\s*)([0-9,]+(?:\.\d+)?)\s*달러(?=에\s*(?:거래|마감)|를\s*(?:기록|돌파))")
_INVALID_INVERSE_CAUSE=re.compile(r",\s*이는\s*투자자들이[^.!?。！？]{0,120}(?:인버스|레버리지)[^.!?。！？]{0,80}매수한\s*결과(?:이다|다)[.!?。！？]?$")
def observed_move_text(text,row,*,title=False):
    names=[str(row.get(k) or "") for k in ("name","ticker")]
    names=[re.escape(x) for x in sorted(set(names),key=len,reverse=True) if x]
    if not names:return text
    # Match only a subject at the beginning of the title or explicitly
    # marked by a Korean subject particle in a body clause.
    lead=r"^\s*(?:"+"|".join(names)+r")(?=\s|[,，:])" if title else r"(?:"+"|".join(names)+r")\s*(?:의\s*주가|은|는|이|가)\s*"
    subject=re.search(lead,text)
    if not subject:return text
    suffix=text[subject.end():]
    m=_MOVE.search(suffix)
    if not m or m.start()>100 or _HISTORICAL.search(text[:subject.end()+m.start()]):return text
    if title and not re.fullmatch(r"\s*(?:마감|세)?[.!?。！？]?\s*",suffix[m.end():]):return text
    # A separate constituent, financial figure or index with its own
    # subject is not the analyzed stock's move.
    prefix=suffix[:m.start()]
    if re.search(r"(?:매출|영업이익|순이익|점유율|금리|원가|배당률|국채|지수(?:는|가)|(?:종목|주식|ETF)(?:은|는|이|가))\s*$",prefix):return text
    if not title and re.search(r"(?:(?:[가-힣]{2,}|[A-Z]{2,})\s*(?:은|는|이|가)\s+)",prefix):return text
    rate=float(row["change_pct"]);n=m["num"].replace("−","-")
    down=m["move"] in ("급락","하락","내림")
    if down!=(rate<0) or (n.startswith("-") and not down) or (n.startswith("+") and down):
        return None
    decimals=len(n.partition(".")[2])
    # Allow normal rounding, but not a different source timestamp's rate.
    if abs(abs(float(n))-abs(rate)) <= .5*10**(-decimals)+1e-8:
        return text
    value=f"{abs(rate):.2f}".rstrip("0").rstrip(".")
    if n.startswith("-"):value="-"+value
    elif n.startswith("+"):value="+"+value
    a=subject.end()+m.start("num"); b=subject.end()+m.end("num")
    fixed=text[:a]+value+text[b:]
    # The paired current dollar price is likewise taken from the same snapshot,
    # never from the old article. If not recorded, retain only the verified move.
    pos=subject.end()+m.end()+len(value)-len(m["num"])
    p=_PRICE.match(fixed[pos:])
    if p:
        price=row.get("observed_price")
        if type(price) in (int,float) and math.isfinite(price) and price>0:
            q=f"{price:.4f}".rstrip("0").rstrip(".")
            fixed=fixed[:pos+p.start(2)]+q+fixed[pos+p.end(2):]
        else:
            return None
    return fixed

def project(row,day,at):
    reply=row.get("reply") or {}
    words=reply.get("lines")
    feature=feature_move(row.get("change_pct"))
    if feature:words=feature_article_lines(words)
    elif isinstance(words,str):words=re.split(r"(?<=[.!?。！？])\s+",words.strip(),maxsplit=1)
    keyword=reply.get("headline_keyword")
    refs=row.get("selected_sources",[])
    if row.get("status")!="raw_response" or reply.get("kind")=="skip" or not valid_text(keyword,100) or not isinstance(words,list) or (not words if feature else len(words)!=2 or not all(valid_text(x,450) for x in words)) or not refs:
        return None
    ticker=row["ticker"]
    if not SYMBOL.fullmatch(ticker) or not valid_text(row["name"],80):return None
    related=[x for x in row.get("etf",{}).get("constituents",[]) if x.get("ticker") in (reply.get("related_tickers") if isinstance(reply.get("related_tickers"),list) else [])]
    title=feature_article_title(reply.get("title")) if feature else ""
    if feature:
        title=observed_move_text(title,row,title=True) if title else ""
        words=[observed_move_text(w,row) for w in words]
        if title is None or any(w is None for w in words):return None
        if row.get("etf",{}).get("leverage",0)<0 and not any(re.search(r"매수|순유입|자금\s*유입",str(p.get("title",""))) for p in refs):
            words=[re.sub(r"으며\.$","다.",_INVALID_INVERSE_CAUSE.sub(".",w)) if _INVALID_INVERSE_CAUSE.search(w) else w for w in words]
    return {**article_related_fields(reply,title),"id":f"us-popular-close-{day}-{ticker}","ticker":ticker,"stock_name":row["name"],"keyword":keyword,"lines":[same_grade_fix(w) for w in words],"sources":refs,"published_at":at.isoformat(),"ai_analyzed_at":row["called_at"],"company_intro":row.get("company_intro",""),"related_members":related,**({"feature_only":True,"change_pct":row["change_pct"]} if feature else {}),**({"title":title} if title else {})}
def publish(row,day,now,read=read_r2_json,write=upload_json):
    item=project(row,day,now)
    if not item:return False
    book=optional(PUBLIC_KEY,read) or {}
    old=[x for x in book.get("items",[]) if x.get("id")!=item["id"] and stamp(x.get("published_at")) and now-dt.timedelta(hours=24)<stamp(x["published_at"])<=now]
    write({"ok":True,"publication_enabled":True,"items":[item]+old},PUBLIC_KEY)
    return True
def call(context,day,etf):
    prompt=PROMPT+FEATURE_TITLE_PROMPT+"\n미국 현지 거래일 "+day+"의 관측시점으로 분석해. 입력한 실제 미국 종목 또는 ETF의 방향이며 다른 시장의 등락과 혼동하지 마. 기사 시각과 내용을 함께 읽고 실제 원인을 설명해. 신용등급 변경 보도의 이전과 이후 등급이 동일하다고 적혀 있으면 등급을 나열하지 말고 기사에 나온 강등·상향 사실만 표현해. JSON 형태: {kind: news 또는 skip, title, headline_keyword, lines: 필요한 분량의 문장 배열, source_ids: 기사 번호 배열, related_tickers: ETF 관련 티커 배열(있을 때)}."
    prompt+="\n모든 종목·ETF의 현재 관측 등락률은 observed_change_pct, 가격은 observed_price를 기준으로 한다. 기사에 적힌 이전 시점 등락률·가격을 현재 값으로 쓰지 않는다. 출처의 과거 수치가 원인 설명에 필요하면 보도 시점 또는 과거라는 점을 명시한다. 다른 종목이나 실적 수치는 원문 그대로 유지한다."
    if etf:prompt+=ETF_PROMPT+"\n인버스 ETF 등락은 기초지수 일일 수익률의 반대 배수 추종 구조로 설명하며 투자자가 매수한 결과라고 단정하지 않는다. 실제 자금 유입·매수 자료가 확인된 경우만 별도로 설명한다."
    prompt+=_wire_taxonomy_instruction(_load_wire_taxonomy(), context.get("sources",context.get("articles",[])))
    payload={"model":MODEL,"temperature":0.2,"reasoning_effort":"low","max_completion_tokens":900,"response_format":{"type":"json_object"},"messages":[{"role":"system","content":prompt},{"role":"user","content":json.dumps(context,ensure_ascii=False)}]}
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"],"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    with urllib.request.urlopen(req,timeout=40) as r:
        raw=json.load(r)
    if raw["choices"][0].get("finish_reason")!="stop":return None,(raw.get("usage") or {}).get("total_tokens",0)
    return json.loads(raw["choices"][0]["message"]["content"]),(raw.get("usage") or {}).get("total_tokens",0)
def save_private_report(report,key,write=private_upload):
    # The established private uploader has its own 64 KiB limit. Preserve full input
    # evidence in per-rank private objects if the daily manifest exceeds it.
    if len(json.dumps(report,ensure_ascii=False,separators=(",",":")).encode("utf-8"))<=65000:
        write(report,key)
        return
    compact=[]
    for row in report["rows"]:
        source_rows=row.get("input_sources")
        mini=dict(row)
        if source_rows:
            row_key=key.removesuffix(".json")+"-rank-"+str(row["rank"])+".json"
            write({"row":row},row_key)
            mini.pop("input_sources",None)
            mini["input_sources_stored"]=True
        compact.append(mini)
    manifest={**report,"rows":compact}
    if len(json.dumps(manifest,ensure_ascii=False,separators=(",",":")).encode("utf-8"))>65000:
        for mini in compact:
            if mini.get("input_sources_stored"):
                for field in ("reply","selected_sources","company_intro","etf"):
                    mini.pop(field,None)
    write(manifest,key)

def attempted_before(day,slot,read=None):
    read=read or optional
    attempted=set()
    # Preserve once-per-symbol/day across all newly scheduled slots and legacy mid.
    for previous in (*ANALYSIS_SLOTS[:ANALYSIS_SLOTS.index(slot)],"mid"):
        prior=read("private/broadcast-popular/us-popular-"+previous+"-"+day+".json")
        attempted.update(r["ticker"] for r in (prior or {}).get("rows",[]) if isinstance(r,dict) and r.get("ticker") and r.get("called_at"))
    return attempted

def run(now, slot="close", rank_data=None):
    from backend.services.news_feed import fetch_stock_news
    from backend.services.news_detail import read_selected_article_details
    from backend.analysis.news.catalog import canonical_us_news_name
    from backend.us_market_ai import read_stored_market_news
    day=now.astimezone(NY).date().isoformat()
    if slot not in ANALYSIS_SLOTS:raise ValueError("invalid_slot")
    key="private/broadcast-popular/us-popular-"+slot+"-"+day+".json"
    if optional(key) is not None:return
    # Pin this slot's one rank snapshot; no separate Kiwoom request here.
    observed,rows=select_rank(rank_data if rank_data is not None else read_r2_json(RANK_KEY),now,slot)
    attempted=attempted_before(day,slot)
    etfs={x["ticker"]:x for x in json.loads(ETF_FILE.read_text())["items"]}
    known=profiles(read_r2_json,session_day(observed))
    by_symbol={x["symbol"]:x for x in rows}
    report={"mode":"us_popular_close","slot":slot,"feature_only":True,"session_date":day,"rank_as_of":observed.isoformat(),"started_at":now.isoformat(),"model":MODEL,"calls":0,"total_tokens":0,"completed":False,"rows":[{"rank":x["rank"],"ticker":x["symbol"],"name":(x["symbol"] if x["symbol"] in etfs else (known.get(x["symbol"]) or {}).get("name") or x["name"]),"change_pct":x["change_pct"],"observed_price":x.get("price"),"status":"waiting"} for x in rows]}
    def save():
        report["updated_at"]=dt.datetime.now(KST).isoformat()
        save_private_report(report,key)
    save()
    cache={}; body_cache={}; market_cache={}
    def collect(sym,name):
        if sym not in cache:
            mark=dt.datetime.now(KST)
            try:
                query="SK하이닉스" if sym=="SKHY" else canonical_us_news_name(name,symbol=sym)
                raw=fetch_stock_news(query,market="미국",limit=50,raise_on_error=True) or []
                cache[sym]=sources(merge_news([], [a for a in (news_item(r,mark) for r in raw) if a],mark),mark,limit=6)
            except Exception:cache[sym]=[]
        return cache[sym]
    def market(asset):
        if not asset:return []
        if asset not in market_cache:
            try:market_cache[asset]=sources(read_stored_market_news(asset),dt.datetime.now(KST),limit=6)
            except Exception:market_cache[asset]=[]
        return market_cache[asset]
    def choose(row):
        sym=row["ticker"]; name=row["name"]
        e=etfs.get(sym)
        if not e:return [dict(p,related_ticker=sym) for p in collect(sym,name)],None
        members=[]
        for m in e.get("constituents",[])[:5]:
            actual=by_symbol.get(m["ticker"])
            members.append({**m,**({"observed_change_pct":actual["change_pct"]} if actual and actual.get("change_pct") is not None else {})})
        candidates=[]
        for m in sorted(members,key=lambda m:abs(m.get("observed_change_pct",0))*float(m.get("weight_pct") or 0),reverse=True):
            papers=collect(m["ticker"],m.get("name_ko") or m["ticker"])
            if papers:candidates.append(dict(papers[0],related_ticker=m["ticker"],kind="구성종목 보도"))
        direct=[dict(p,related_ticker=sym,kind="ETF 직접 보도") for p in collect(sym,sym)]
        broad=[dict(p,related_ticker=None,kind="시장·업종 보도") for p in market(MARKET_SOURCE.get(sym))]
        # The tested 3+3 source mix is retained when a market exists; actual ETF-specific articles
        # and distinct constituent coverage fill available positions. No unrelated market fallback.
        merged=(direct[:1]+broad[:2 if direct else 3]+candidates[:3]+direct[1:]+broad[2 if direct else 3:]+candidates[3:]) if broad else direct[:3]+candidates[:3]+direct[3:]+candidates[3:]
        seen=set(); papers=[]
        for p in merged:
            if p["url"] not in seen:
                seen.add(p["url"]);papers.append(p)
            if len(papers)==6:break
        return papers,{"ticker":sym,"tracks":e["tracks"],"leverage":e["leverage"],"constituent_basis":e["constituent_basis"],"constituents_as_of":e["constituents_as_of"],"constituents":members}
    def enrich(papers):
        missing=[p for p in papers if p["url"] not in body_cache]
        try:
            details=read_selected_article_details(missing,limit=len(missing),with_sources=True,skip_links=True) if missing else []
            for p,d in zip(missing,details):
                body=clean(d.get("text")) if isinstance(d,dict) else ""
                body_cache[p["url"]]=body[:1200] if len(body)>=300 else ""
        except Exception:pass
        return [dict(p,body=body_cache.get(p["url"]) or p["body"]) for p in papers]
    last=None
    for row in report["rows"]:
        if not feature_move(row.get("change_pct")):
            row["status"]="below_feature_threshold";save();continue
        if row["ticker"] in attempted:
            row["status"]="already_analyzed_today";save();continue
        if row["ticker"] not in etfs and re.search(r"ETF|ETN|인버스|레버리지",row["name"],re.I):
            row["status"]="etf_profile_missing";save();continue
        try:
            papers,etf=choose(row)
            row["company_intro"]=(known.get(row["ticker"]) or {}).get("intro","")
            if etf:row["etf"]=etf
            papers=[dict(p,id=i+1) for i,p in enumerate(enrich(papers))]
            row["input_sources"]=[{k:p[k] for k in ("id","title","url","at","kind","related_ticker")} for p in papers]
            if not papers:row["status"]="no_collected_news";save();continue
            context={"name":row["name"],"ticker":row["ticker"],"direction":"상승" if row["change_pct"]>0 else "하락","observed_at":observed.isoformat(),"sources":[{k:v for k,v in p.items() if k!="url"} for p in papers]}
            context.update(observed_change_pct=row["change_pct"],observed_price=row.get("observed_price"))
            if etf:context.update(etf=etf)
            if last is not None:
                delay=300-(time.monotonic()-last)
                if delay>0:time.sleep(delay)
            row["status"]="calling";row["called_at"]=dt.datetime.now(KST).isoformat()
            attempted.add(row["ticker"])
            report["calls"]+=1;save()
            answer,tokens=call(context,day,etf)
            row["tokens"]=tokens;report["total_tokens"]+=tokens
            if not isinstance(answer,dict):row["status"]="groq_incomplete"
            else:
                row["reply"]=answer
                ids=answer.get("source_ids")
                row["selected_sources"]=[p for p in row["input_sources"] if isinstance(ids,list) and p["id"] in ids]
                row["status"]="model_skip" if answer.get("kind")=="skip" else "raw_response"
            save()
            if row["status"]=="raw_response":
                row["published"]=publish(row,day,dt.datetime.now(KST));save()
            print("US_POPULAR_CLOSE_ROW="+json.dumps({"rank":row["rank"],"ticker":row["ticker"],"status":row["status"],"tokens":tokens,"published":row.get("published",False)}),flush=True)
        except urllib.error.HTTPError as exc:
            row["status"]="http_"+str(exc.code);save()
            if exc.code in (401,403,429):
                report["stopped"]=row["status"];break
        except Exception as exc:
            row["status"]="error_"+type(exc).__name__;save()
        finally:
            if row.get("called_at"):last=time.monotonic()
    report["completed"]=True;save()
    print("US_POPULAR_CLOSE_RESULT="+json.dumps({"session":day,"calls":report["calls"],"tokens":report["total_tokens"],"published":sum(bool(x.get("published")) for x in report["rows"]),"stopped":report.get("stopped")}),flush=True)
def start_window(now):
    return analysis_slot(now) is not None

def main():
    storage_environment()
    print("US_POPULAR_CLOSE_READY",flush=True)
    last=None
    while True:
        now=dt.datetime.now(KST)
        identity=slot_identity(now)
        if identity and last!=identity:
            try:
                # The collector owns the one Kiwoom query. Wait for its same-slot
                # snapshot instead of consuming a previous slot's rank.
                rank_data=read_r2_json(RANK_KEY)
                select_rank(rank_data,now,identity[1])
            except Exception:
                time.sleep(30)
                continue
            last=identity
            try:
                run(now,identity[1],rank_data)
            except Exception as exc:
                print("US_POPULAR_CLOSE_ERROR="+type(exc).__name__,flush=True)
        time.sleep(30)
if __name__=="__main__":
    main()
