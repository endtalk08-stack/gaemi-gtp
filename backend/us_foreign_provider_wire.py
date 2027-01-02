"""Korean one-line foreign news wire. Independent of own-news AI and other providers."""
from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import re
import urllib.parse
from pathlib import Path

from backend import us_reuters_weekend as quota20
from backend.us_bitcoin_own_news import clean, date, read_state, write_state
from backend.us_stock_news_scope import US_NEWS_NAMES
from backend.us_macro_news import upload_json

PROVIDERS = {"globenewswire": "GlobeNewswire", "coinness": "CoinNess", "tokenpost": "TokenPost"}
DOMAINS = {"globenewswire": {"globenewswire.com"}, "coinness": {"coinness.com"}, "tokenpost": {"tokenpost.kr","tokenpost.com"}}
OBJECT_KEY = "news/stocks/us/FOREIGNWIRE.json"
STATE_PATH = Path("/var/lib/gaemigtp-news/us-foreign-provider-wire-state.json")
EVERY = dt.timedelta(minutes=5)
KEEP = dt.timedelta(hours=24)
FUTURE_TOLERANCE = dt.timedelta(minutes=5)
MIDS = {"시장":{"지수","가상자산","지표","금리","정책","국제","원자재","경제","수급","ETF"},
        "종목":{"일정","투자의견","실적","어닝콜","기술적","수급","계약","제품","재무","인수합병","경영","법률","움직임","왜 올랐어?","왜 하락했어?"},
        "섹터":{"섹터"}}

# Same headline-only source rules as BeInCrypto, with no model dependency.
def direct_tickers(title):
    # All known company aliases are checked against the headline itself, not tags.
    aliases=getattr(quota20,"_NAME_ALIASES",{})
    scope={}
    candidates=[]
    for raw,name in US_NEWS_NAMES.items():
        key=quota20._company_key(raw)
        scope[key]={"name":name,"symbol":raw,"aliases":list(dict.fromkeys([name,*aliases.get(key,[]),*aliases.get(raw,[])]))}
        candidates.append(key)
    return quota20.verified_stock_symbols(title,candidates,scope)


def source_category(article):
    headline=article["title"];body=article.get("body","")
    ticks=direct_tickers(headline)
    lead=clean(body[:650])
    inp={"headline":headline,"body":body,"tickers":ticks}
    pair=quota20.classify_reuters(inp)
    if pair:
        m,k=pair
        if m in {"업종","테마","섹터"}:return "섹터","섹터"
        if m=="종목" and ticks and k in MIDS["종목"]:return m,k
        if m=="시장" and k in MIDS["시장"]:return m,k
    # Prefer explicit headline evidence to incidental references in body.
    if re.search(r"연준|FOMC|중앙은행|금리|국채\s*(?:금리|수익률)",headline,re.I):return "시장","금리"
    if re.search(r"이란|이스라엘|호르무즈|중동|우크라이나|러시아|전쟁|외교|분쟁|지정학",headline,re.I):return "시장","국제"
    if re.search(r"유럽\s*(?:증시|주식)|미국\s*증시|뉴욕\s*증시|나스닥|코스피|코스닥|S\s*&\s*P",headline,re.I):return "시장","지수"
    if ticks and re.search(r"실적|인도량|매출|신차|주가|기업|CEO|경영|거래|계약|주식|투자|상장",headline,re.I):
        if re.search(r"실적|인도량|매출|이익",headline):return "종목","실적"
        if "계약" in headline:return "종목","계약"
        if re.search(r"제품|신차|출시",headline):return "종목","제품"
        if "주가" in headline:return "종목","움직임"
        return "종목","경영"
    if re.search(r"비트코인|이더리움|리플|바이낸스|암호화폐|가상자산|스테이블코인|\b(?:BTC|ETH|XRP|USDT|USDC)\b",headline,re.I):return "시장","가상자산"
    if re.search(r"유가|원자재|원유|금값|구리\s*(?:가격|선물)",headline):return "시장","원자재"
    if re.search(r"경제|물가|인플레이션|GDP|고용",headline,re.I):return "시장","경제"
    if re.search(r"정책|규제|관세|법안",headline):return "시장","정책"
    # Unknown sources remain pending for inspection, never guessed as BTC.
    if not ticks and re.search(r"증시|주식시장|주가지수",lead):return "시장","지수"
    return None


def fetch_list(getter=None):
    getter = getter or quota20.tv
    data = getter("", {"provider": ",".join(PROVIDERS), "lang": "ko", "paginate": "true", "limit": 200})
    if not isinstance(data,dict) or not isinstance(data.get("items"),list):
        raise ValueError("bad_list")
    return data["items"]

def provider_id(row):
    obj=row.get("provider")
    return str(obj.get("id") if isinstance(obj,dict) else obj or "").lower()

def _article_link(row, provider):
    # Only links actually returned by the source. Do not construct article IDs.
    for field in ("sourceUrl","source_url","originalUrl","original_url","url","link"):
        raw=row.get(field)
        if not isinstance(raw,str) or any(ch in raw for ch in "\\\r\n"):continue
        try:
            u=urllib.parse.urlsplit(raw)
            host=(u.hostname or "").lower()
        except ValueError:continue
        if (u.scheme=="https" and not u.username and not u.password and u.path not in ("","/")
            and any(host==d or host.endswith("."+d) for d in DOMAINS[provider])):
            return raw
    story=row.get("storyPath")
    if not isinstance(story,str) or not story.startswith("/news/") or any(ch in story for ch in "\\\r\n"):return ""
    u=urllib.parse.urlsplit(story)
    if u.scheme or u.netloc or len(u.path.split("/"))<3 or u.path.rstrip("/")=="/news":return ""
    return "https://kr.tradingview.com"+story

def select(rows, now):
    out={}
    for row in rows:
        if not isinstance(row,dict):continue
        provider=provider_id(row)
        if provider not in PROVIDERS:continue
        nid=row.get("id")
        title=clean(row.get("title"))
        stamp=row.get("published")
        if not isinstance(nid,str) or not nid.strip() or not title or type(stamp) not in (int,float):continue
        try:
            published=dt.datetime.fromtimestamp(stamp,dt.timezone.utc)
        except (ValueError,OverflowError,OSError):continue
        if not now-KEEP<=published<=now+FUTURE_TOLERANCE:continue
        url=_article_link(row,provider)
        if not url:continue
        ident=hashlib.sha256((provider+":"+nid).encode()).hexdigest()[:16]
        # Unknown classifications remain visible. Never infer from provider tags.
        inferred=source_category({"title":title}) or ("미분류","미분류")
        main,category=inferred
        tickers=direct_tickers(title)
        markets=quota20.source_market_links({"headline":title,"body":""},{"main_category":"시장","markets":[]})
        # Market mapping is restricted to an explicit headline asset + event.
        # Add direct BTC shorthand and flow phrasing missing in old source rules.
        if "비트코인" not in markets and re.search(r"(?:비트코인|\bBTC\b).{0,35}(?:가격|급등|급락|상승|하락|반등|약세|강세|ETF|순\s*(?:유입|유출)|청산)",title,re.I):
            markets.append("비트코인")
        published_at=published.isoformat()
        article={"id":ident,"source_id":nid,"provider_id":provider,"source":PROVIDERS[provider],
                 "provider":PROVIDERS[provider],"publication_enabled":True,
                 "main_category":"외신","source_main_category":main,"category":category,
                 "article_format":"foreign_wire","title":title,"keyword":"","issues":[],
                 "tickers":tickers,"markets":markets,"url":url,"source_url":url,
                 "published_at":published_at,"source_published_at":published_at}
        # Same ID from same source retains newest original version.
        if ident not in out or published_at>out[ident]["published_at"]:
            out[ident]=article
    return sorted(out.values(),key=lambda r:(r["published_at"],r["id"]),reverse=True)

def upload(payload):
    upload_json(payload, OBJECT_KEY)

def run(now=None, *, state_path=STATE_PATH, list_fetcher=fetch_list, uploader=upload):
    now=now or dt.datetime.now(dt.timezone.utc)
    path=Path(state_path)
    with open(str(path)+".lock","a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status":"busy","new":0}
        state=read_state(path)
        last=date(state.get("last_checked"))
        if last and now-last<EVERY:
            return {"status":"not_due","new":0}
        state["last_checked"]=now.isoformat()
        prior=state["items"]
        state["items"]=[r for r in prior if now-KEEP<=(date(r.get("source_published_at")) or now-KEEP*2)<=now+FUTURE_TOLERANCE]
        state["dirty"]=bool(state.get("dirty") or len(prior)!=len(state["items"]) or not last)
        write_state(state,path) # Reserve cadence before consuming one request.
        def flush():
            if state["dirty"]:
                uploader({"ok":True,"publication_enabled":True,"generated_at":now.isoformat(),"items":state["items"]})
                state["dirty"]=False
                write_state(state,path)
        try:
            rows=list_fetcher()
            if not isinstance(rows,list):raise ValueError("bad_list")
            candidates=select(rows,now)
        except Exception:
            # Preserve last successful content (except expiry) and retry next cadence.
            flush()
            raise
        existing={r["id"]:r for r in state["items"]}
        fresh=0
        for r in candidates:
            if r["id"] not in existing:fresh+=1
            old=existing.get(r["id"])
            if old is None or r["published_at"]>=old["published_at"]:existing[r["id"]]=r
        merged=sorted(existing.values(),key=lambda r:(r["published_at"],r["id"]),reverse=True)
        if merged!=state["items"]:
            state["items"]=merged
            state["dirty"]=True
        write_state(state,path)
        flush()
        return {"status":"published" if fresh else "no_new","new":fresh,"candidates":len(candidates),
                "count":len(merged),"providers":{p:sum(r["provider_id"]==p for r in merged) for p in PROVIDERS},
                "returned":len(rows)}

if __name__=="__main__":
    print("[foreign-provider-wire] "+json.dumps(run(),ensure_ascii=False),flush=True)
