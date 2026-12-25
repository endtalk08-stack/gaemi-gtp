"""Test two Reuters actual article bodies; link/disclaimer-only articles never reach AI."""
import datetime as dt, json, re, sys, time, urllib.request, urllib.parse, urllib.error, sqlite3
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app");sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
from backend.tv_news_collect import api_key
from backend.us_alpaca_public_export import cached_profiles,shared_profiles
from backend.us_stock_news_scope import canonical_news_symbol
KST=dt.timezone(dt.timedelta(hours=9));now=dt.datetime.now(dt.timezone.utc)
def emit(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def tv(path,params=None):
    req=urllib.request.Request("https://api.tradingviewapi.com/api/news"+path+("?" + urllib.parse.urlencode(params) if params else ""),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=20) as r:return json.load(r).get("data") or {}
SKIP_TYPES={"disclaimer","copyright","byline","author","advertisement","image","figure","related","relatedNews"}
def clean_body(ast):
    def inline(node):
        if isinstance(node,str):return node
        if isinstance(node,list):return " ".join(inline(x) for x in node if x is not None)
        if isinstance(node,dict) and node.get("type") not in SKIP_TYPES:
            return inline(node.get("children",node.get("text","")))
        return ""
    def blocks(node):
        if isinstance(node,str):return [node]
        if isinstance(node,list):return [b for x in node for b in blocks(x)]
        if not isinstance(node,dict) or node.get("type") in SKIP_TYPES:return []
        if node.get("type") in ("p","h1","h2","h3","h4","li","blockquote"):
            return [inline(node)]
        return blocks(node.get("children",node.get("text","")))
    out=[]
    for text in blocks(ast):
        s=p.clean(text)
        if not s or re.match(r"^(?:-+\s*)?(?:출처\s*링크|참고\s*:\s*로이터는|면책사항|기사\s*전문을\s*읽어보세요|Source\s*link|Reuters has not|Disclaimer|https?://)",s,re.I):continue
        if "로이터는 영어 원어민이 아닌 독자들" in s or "Reuters has not verified" in s:continue
        out.append(s)
    return "\n\n".join(out)
# Verify against the two known link-only responses before making any AI request.
assert not clean_body({"type":"root","children":[{"type":"p","children":["-- 출처 링크: https://example.com"]},{"type":"p","children":["-- 참고: 로이터는 이 기사를 확인하지 않았으며, 그 정확성을 보증하지 않는다"]},{"type":"disclaimer","children":[{"type":"p","children":["공통 안내"]}]}]})
assert clean_body({"type":"root","children":[{"type":"p","children":["주가가 올랐다."]},{"type":"disclaimer","children":["면책"]}]})=="주가가 올랐다."
with sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
    db.execute("PRAGMA query_only=ON");profiles={**cached_profiles(db),**shared_profiles(Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3"))}
    calls=db.execute("SELECT count(*) FROM usage WHERE at>?",(now.timestamp()-86400,)).fetchone()[0]
    last=db.execute("SELECT coalesce(max(at),0) FROM usage").fetchone()[0]
if calls>98:emit("STOP","daily_headroom_low");sys.exit(0)
rows=tv("",{"provider":"reuters","lang":"ko","paginate":"true","limit":30}).get("items") or []
rows=[r for r in rows if (r.get("provider") or {}).get("id")=="reuters" and r.get("id") and isinstance(r.get("published"),(int,float))]
rows.sort(key=lambda r:r["published"],reverse=True)
# Select the examples the user showed: detailed semiconductor policy and market close.
targets=[("정책·업종",lambda title:"트럼프가 서명할" in title and "반도체" in title),("시장",lambda title:"크리스마스 이브" in title and "월가 상승 마감" in title)]
selected=[]
for role,match in targets:
    for r in rows:
        if not match(str(r.get("title",""))):continue
        detail=tv("/"+urllib.parse.quote(r["id"],safe=""))
        if detail.get("id")!=r["id"]:continue
        body=clean_body(detail.get("astDescription"))
        if not body:emit("SKIP",{"title":r["title"],"reason":"no_article_body"});continue
        selected.append((role,r,detail,body));break
if len(selected)<2:
    emit("STOP",{"reason":"fewer_than_two_matching_bodies","count":len(selected)})
names=p.ranking();groq=p.first("GROQ_API_KEY")
for i,(role,row,detail,body) in enumerate(selected,1):
    syms=list(dict.fromkeys(canonical_news_symbol(s.get("symbol","").split(":")[-1]) for s in row.get("relatedSymbols",[]) if isinstance(s,dict) and canonical_news_symbol(s.get("symbol","").split(":")[-1]) in names))
    name=names[syms[0]] if syms else "시장"
    emit("SOURCE",{"article":i,"type":role,"title":row["title"],"published_kst":dt.datetime.fromtimestamp(row["published"],KST).isoformat(),"body_chars":len(body),"symbols":syms,"permission":detail.get("permission"),"storyPath":row.get("storyPath"),"paragraphs":len(body.split("\n\n"))})
    inp={"id":1,"ticker":syms[0] if syms else "MARKET","tickers":syms,"name":name,"headline":row["title"],"summary":"","body":body,"company_profiles":{s:profiles[s] for s in syms if s in profiles},"missing_profiles":[s for s in syms if s not in profiles],"company_names":{s:names[s] for s in syms}}
    _,raw,_=p.request_payload([inp]);payload=json.loads(raw)
    # This is the isolated test of the same free-summary model, not a change to Alpaca.
    # Reuters market-wide articles require one market/sector label rather than a forced stock label.
    payload["messages"][0]["content"]+="\n이번 테스트는 로이터 시장·업종 뉴스다. 전체 시장·경제·정책이나 업종 흐름을 직접 다루는 기사이면 category에 시장 또는 업종을 사용할 수 있다. 원문 사건과 구체적인 배경을 보존한다."
    assert body and "자동 번역 기능 사용으로 인한" not in body
    gap=max(0,65-(time.time()-last))
    if gap:time.sleep(gap)
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+groq,"Content-Type":"application/json","User-Agent":"gaemiGTP-private-reuters-test/1.0"},method="POST")
    last=time.time()
    try:
        with urllib.request.urlopen(req,timeout=40) as response:ans=json.load(response)
        choice=ans["choices"][0];a=json.loads(choice["message"]["content"])["items"][0]
        usage=ans.get("usage") or {}
        emit("SUMMARY",{"article":i,"title":a.get("title"),"keyword":a.get("keyword"),"category":a.get("category"),"lines":a.get("lines"),"publish":a.get("publish"),"related_sectors":a.get("related_sectors"),"related_themes":a.get("related_themes"),"usage":{k:usage.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens")},"finish_reason":choice.get("finish_reason")})
    except urllib.error.HTTPError as e:
        emit("STOP",{"status":e.code,"retry_after":e.headers.get("retry-after")});break
emit("NO_PRODUCTION_WRITE",True)
