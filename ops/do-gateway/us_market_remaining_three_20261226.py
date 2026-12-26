"""One private, at-most-three-article pilot per remaining US market. Never publish."""
import datetime as dt
import json,os,re,sys,time,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend import us_market_ai as m
from backend.services.news_detail import read_selected_article_details
KEY="private/broadcast-popular/us-market-remaining-three-20261226.json"
ASSETS=("sp500","dow","sox","gold","wti","dxy","us10y","btc","usdkrw")
OLD="""3. lines는 정확히 2개, 각 1문장, 뉴스 기사체로 쓰세요. 원인은 한 단계만 쓰세요.
   - lines[0]: 대상 이름으로 시작해서, 가격이 움직인 직접 원인
   - lines[1]: lines[0]을 반복하지 말고, 그 원인이 대상에 어떻게 영향을 주었는지 한 가지만"""
NEW="""3. lines는 문장 수 제한 없이 기사 내용에 맞는 분량으로 작성하세요. 첫 문장은 대상 이름으로 시작해 직접 원인을 설명하세요. 이후에는 원인과 직접 관련된 사실, 수치, 배경과 영향을 원문 근거로 충분히 설명하세요. 반복·무관한 정보·근거 없는 추측·출처 번호 표기는 제외하세요. 각 항목은 다.로 끝나는 완결된 뉴스 기사체 문장입니다. source_ids에 실제 사용한 기사 번호를 반드시 포함하세요."""
assert OLD in m.SYSTEM_PROMPT
PROMPT=m.SYSTEM_PROMPT.replace(OLD,NEW,1)+"\nJSON의 정확한 필드는 keywords, lines, source_ids입니다. 예시: {\"keywords\":[\"직접 원인으로 상승\"],\"lines\":[\"대상이 실제로 상승했다.\"],\"source_ids\":[1]}. 근거 없으면 세 배열 모두 비우세요."
OUTLOOK=re.compile(r"내년|다음\s*주|전망|목표주가|연간|올해|주간|연초|2027년")
DAILY=re.compile(r"마감|거래일|이날|오늘|전날|지난[ ]?24일|24일|25일|26일")
def relevant(asset,title):
    # Evaluation-only screening. Avoid stories clearly about a different asset or period.
    t=title
    if OUTLOOK.search(t) and not DAILY.search(t): return False
    if asset in {"sp500","dow"}:
        if re.search(r"목표주가|고점 대비|개별|세레브라스",t):return False
    if asset=="sox":
        if re.search(r"목표주가|저평가론|내년 전망",t):return False
    if asset=="gold":
        if re.search(r"산지|순금|18k|살 때|팔 때|돌반지|금은방|주얼리",t,re.I):return False
        if not re.search(r"국제 금|금값|금 선물|금 현물",t):return False
    if asset=="wti":
        if re.search(r"석유 최고가격|주유소|유류세|휘발유",t):return False
    if asset=="us10y" and not re.search(r"상승|하락|급락|급등|마감|약세|강세|혼조|반등|보합|내려|올라",t):
        return False
    if asset=="btc":
        if not re.search(r"비트코인|BTC",t,re.I) or re.search(r"주가|목표주가|상장사|쓰레스홀드|알트코인|토큰|업비트|매각에",t):return False
    if asset=="usdkrw":
        if not re.search(r"원·달러|원/달러|원달러|서울외환시장|원화",t):return False
    return True
def main():
    kr.storage_environment()
    report={"mode":"private_us_market_three_per_asset","completed":False,"results":[]}
    def save():kr.private_upload(report,KEY)
    save()
    quotes=m.fetch_quotes(ASSETS);now=dt.datetime.now(dt.timezone.utc);last=None
    for asset in ASSETS:
        row={"asset":asset,"name":m.ASSETS[asset]["name"],"status":"preparing","quote":quotes.get(asset)}
        report["results"].append(row);save()
        quote=quotes.get(asset)
        if not quote:
            row["status"]="no_quote";save();continue
        row["direction"]=m.direction(asset,quote)
        if row["direction"]=="보합":
            row["status"]="flat";save();continue
        raw=m.read_stored_market_news(asset)
        candidates,_=m.select_naver(asset,raw,now)
        selected=[x for x in candidates if relevant(asset,x["title"])][:3]
        row.update(stored=len(raw),selected=len(selected))
        if not selected:
            row["status"]="no_relevant_news";save();continue
        try:
            details=read_selected_article_details([{"title":r["title"],"url":r["url"]} for r in selected],limit=len(selected),with_sources=True,skip_links=True)
            for r,d in zip(selected,details or []):
                t=str((d or {}).get("text") or "").strip() if isinstance(d,dict) else ""
                if len(t)>=300:r["body"]=t[:m.BODY_CHARS]
        except Exception as e:row["body_error"]=type(e).__name__
        row["sources"]=[{"title":r["title"],"body_chars":len(r.get("body") or ""),"description_chars":len(r.get("description") or ""),"published_at":r["_published"].isoformat(),"url":r["url"]} for r in selected]
        if not any(len(r.get("body") or r.get("description") or "")>=80 for r in selected):
            row["status"]="no_informative_body";save();continue
        msg=m.build_user_message(asset,quotes,selected)
        row["input_chars"]=len(msg)
        # Keep requests at least 65 seconds apart; unchanged production schedule.
        if last is not None:time.sleep(max(0,65-(time.monotonic()-last)))
        payload={"model":m.MODEL,"temperature":0.2,"max_completion_tokens":1500,"reasoning_effort":"low","response_format":{"type":"json_object"},"messages":[{"role":"system","content":PROMPT},{"role":"user","content":msg}]}
        req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"],"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
        row["status"]="calling";save();last=time.monotonic()
        try:
            with urllib.request.urlopen(req,timeout=60) as f:
                result=json.load(f);row["limits"]={k:v for k,v in f.headers.items() if k.lower().startswith("x-ratelimit-")}
            choice=result["choices"][0];x=json.loads(choice["message"]["content"])
            row.update(answer=x,usage=result.get("usage"),finish_reason=choice.get("finish_reason"))
            ids=x.get("source_ids");lines=x.get("lines");tags=x.get("keywords")
            if tags==[] and lines==[]:row["status"]="no_reason"
            elif not isinstance(ids,list) or not ids or not all(type(i) is int and 1<=i<=len(selected) for i in ids):row["status"]="missing_source_ids"
            elif not isinstance(lines,list) or not lines or not isinstance(tags,list) or len(tags)!=1:row["status"]="invalid_shape"
            elif not m.polite(x):row["status"]="bad_tone"
            else:row["status"]="complete"
        except urllib.error.HTTPError as e:
            row["status"]="http_"+str(e.code)
            try:
                err=json.loads(e.read()).get("error",{});row["error_code"]=err.get("code")
            except Exception:pass
            save()
            if e.code in (401,403,429):break
        except Exception as e:row["status"]=type(e).__name__
        save()
        print("MARKET_PILOT="+json.dumps({"asset":asset,"status":row["status"],"count":row["selected"],"tokens":(row.get("usage") or {}).get("total_tokens")},ensure_ascii=False),flush=True)
    report["completed"]=True;save()
if __name__=="__main__":main()
