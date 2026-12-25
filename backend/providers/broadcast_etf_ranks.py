"""Broadcast-only ETF ranking: shared, on-demand snapshots; no trade or news writes."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import math
import os
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request

KST=ZoneInfo("Asia/Seoul")
KR_ETFS={
    "091160":"반도체","0105D0":"AI소프트웨어","445290":"로봇","487240":"AI전력설비",
    "0098F0":"원자력","305720":"2차전지","091180":"자동차","0115D0":"조선",
    "463250":"방산·우주","266420":"헬스케어","102970":"증권","091170":"은행",
    "0008T0":"화장품","117460":"에너지화학","139220":"건설","138530":"LG그룹","266360":"콘텐츠",
}
KR_SOURCE="kis:etf-multprice+component-stock-price"
KR_HOLIDAYS={"2026-12-25","2026-12-31","2027-01-01"}
_CACHE_DIR=Path("/var/lib/gaemigtp-news")
_lock=threading.Lock()
_cache={}
_invalid_until={}
_running=set()

def number(v):
    if isinstance(v,bool) or v is None: return None
    try:
        n=float(str(v).replace(",","").strip())
        return n if math.isfinite(n) else None
    except (ValueError,TypeError): return None

def signed(v, sign):
    n=number(v)
    if n is None:return None
    if str(sign) in ("4","5"):return -abs(n)
    if str(sign) in ("1","2"):return abs(n)
    if str(sign)=="3":return 0.0
    return n

def auth():
    from backend.kis_night_futures_feed import get_access_token
    key,secret=os.getenv("KIS_APP_KEY","").strip(),os.getenv("KIS_APP_SECRET","").strip()
    if not key or not secret:raise ValueError("kis_unavailable")
    return get_access_token(key,secret),key,secret

def read(path,tr,params,credentials):
    from backend.kis_night_futures_feed import REST_BASE
    from backend import us_quote_change as close_service
    token,key,secret=credentials
    req=urllib.request.Request(REST_BASE+path+"?"+urllib.parse.urlencode(params),
        headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":tr,"custtype":"P"})
    # Reuse the existing service-wide KIS spacing; no parallel burst.
    with close_service._KIS_READ_LOCK:
        delay=close_service._KIS_NEXT_READ-time.monotonic()
        if delay>0:time.sleep(delay)
        close_service._KIS_NEXT_READ=time.monotonic()+.6
        with urllib.request.urlopen(req,timeout=8) as r:data=json.load(r)
    if data.get("rt_cd")!="0":raise ValueError("kis_read_rejected")
    return data

def kr_phase(now):
    t=now.astimezone(KST);day=t.date()
    def trading(d):return d.weekday()<5 and d.isoformat() not in KR_HOLIDAYS
    live=trading(day) and (9,0)<=(t.hour,t.minute)<(15,30)
    if not trading(day) or (t.hour,t.minute)<(9,0):
        day-=timedelta(days=1)
        while not trading(day):day-=timedelta(days=1)
    return ("live" if live else "close",day.isoformat())

def kr_etf_rows(credentials,request=read):
    params={}
    for i,sym in enumerate(KR_ETFS,1):
        params.update({f"FID_COND_MRKT_DIV_CODE_{i}":"J",f"FID_INPUT_ISCD_{i}":sym})
    data=request("/uapi/domestic-stock/v1/quotations/intstock-multprice","FHKST11300006",params,credentials)
    rows={}
    for x in data.get("output",[]):
        sym=str(x.get("inter_shrn_iscd","")).strip()
        price=number(x.get("inter2_prpr"));base=number(x.get("inter2_prdy_clpr"))
        rate=signed(x.get("prdy_ctrt"),x.get("prdy_vrss_sign"))
        name=x.get("inter_kor_isnm")
        if sym not in KR_ETFS or not name or price is None or base is None or min(price,base)<=0 or rate is None:continue
        if abs((price/base-1)*100-rate)>.025:continue
        rows[sym]={"code":sym,"name":KR_ETFS[sym],"market_name":str(name)+" · ETF 등락률","change_pct":rate}
    if set(rows)!=set(KR_ETFS) or not any(r["change_pct"] for r in rows.values()):
        raise ValueError("kr_etf_prices_incomplete")
    return list(rows.values())

def kr_members(symbol,credentials,descending,request=read):
    d=request("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",
        {"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":symbol,"FID_COND_SCR_DIV_CODE":"11216"},credentials)
    unique={}
    for x in d.get("output2",[]):
        sym=str(x.get("stck_shrn_iscd") or "").strip();name=x.get("hts_kor_isnm")
        cap=number(x.get("hts_avls"));rate=signed(x.get("tday_rsfl_rate"),x.get("prdy_vrss_sign"))
        if not re.fullmatch(r"[0-9A-Z]{6}",sym) or not isinstance(name,str) or not name or cap is None or cap<=0 or rate is None:continue
        unique[sym]={"symbol":sym,"name":name,"change_pct":rate,"market_cap":cap}
    candidates=sorted(unique.values(),key=lambda x:(-x["market_cap"],x["symbol"]))[:10]
    result=sorted(candidates,key=lambda x:(-x["change_pct"] if descending else x["change_pct"],x["symbol"]))[:3]
    if len(result)!=3:raise ValueError("kr_etf_members_incomplete")
    return result

def build_kr(now,request=read,credentials=None):
    credentials=credentials or auth()
    rows=sorted(kr_etf_rows(credentials,request),key=lambda x:(-x["change_pct"],x["code"]))
    count=len(rows)
    strong=[{**x,"rank":i+1,"stocks":kr_members(x["code"],credentials,True,request)} for i,x in enumerate(rows[:3])]
    weak=[{**x,"rank":count-i,"stocks":kr_members(x["code"],credentials,False,request)} for i,x in enumerate(reversed(rows[-3:]))]
    mode,day=kr_phase(now)
    return {"ok":True,"market":"kr","source":KR_SOURCE,"mode":mode,"session_date":day,"as_of":now.isoformat(),
        "fetched_at":now.isoformat(),"stale":False,"sector_count":count,"valid_count":count,"layout_version":2,
        "items":strong+weak[:1],"weak_items":weak}

def valid_snapshot(data,market,source,count,now):
    try:
        if data.get("ok") is not True or data.get("market")!=market or data["source"]!=source or data["sector_count"]!=count or data["valid_count"]!=count:return False
        stamp=datetime.fromisoformat(data["fetched_at"])
        if not timedelta(0)<=now-stamp<=timedelta(days=10):return False
        strong=data["items"][:3];weak=data["weak_items"]
        if len(strong)!=3 or len(weak)!=3 or [r["rank"] for r in strong+weak]!=[1,2,3,count,count-1,count-2]:return False
        if len({r["code"] for r in strong+weak})!=6:return False
        return all(isinstance(r["name"],str) and number(r["change_pct"]) is not None and len(r["stocks"])==3
            and len({s["symbol"] for s in r["stocks"]})==3
            and all(isinstance(s["name"],str) and number(s["change_pct"]) is not None for s in r["stocks"]) for r in strong+weak)
    except (KeyError,TypeError,ValueError,AttributeError):return False

def _read_saved(market,source,count,now):
    try:
        p=_CACHE_DIR/f"broadcast-etf-ranks-{market}.json"
        if p.stat().st_size>250000:return None
        d=json.loads(p.read_text())
        return d if valid_snapshot(d,market,source,count,now) else None
    except (OSError,ValueError):return None

def _save(market,data):
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=_CACHE_DIR,prefix=".etf-rank-",delete=False) as f:
            tmp=f.name;json.dump(data,f,ensure_ascii=False,separators=(",",":"))
        os.replace(tmp,_CACHE_DIR/f"broadcast-etf-ranks-{market}.json")
    except OSError:pass
    finally:
        if tmp:
            try:Path(tmp).unlink(missing_ok=True)
            except OSError:pass

def cached(market,source,count,phase,builder,ttl=120):
    now=datetime.now(timezone.utc);mode,day=phase(now)
    with _lock:
        current=_cache.get(market)
        if current is None:current=_read_saved(market,source,count,now)
        if current and valid_snapshot(current,market,source,count,now):
            _cache[market]=current
            age=(now-datetime.fromisoformat(current["fetched_at"])).total_seconds()
            fresh=current.get("session_date")==day and current.get("mode")==mode and (mode=="close" or age<ttl)
            if fresh:return current
        else:current=None;_cache.pop(market,None)
        if market not in _running and time.monotonic()>=_invalid_until.get(market,0):
            _running.add(market)
            def worker():
                try:
                    data=builder(now)
                    if not valid_snapshot(data,market,source,count,datetime.now(timezone.utc)):raise ValueError("invalid_etf_rank")
                    # No snapshot across opening/closing boundaries.
                    if phase(datetime.now(timezone.utc))!=phase(now):raise ValueError("session_changed")
                    _save(market,data)
                    with _lock:_cache[market]=data
                except Exception as exc:
                    print("ETF_RANK_REFRESH_FAILED",market,type(exc).__name__,flush=True)
                    with _lock:_invalid_until[market]=time.monotonic()+120
                finally:
                    with _lock:_running.discard(market)
            threading.Thread(target=worker,name=f"broadcast-etf-{market}",daemon=True).start()
        return {**current,"stale":True} if current else {"ok":False,"market":market,"source":source,"error":"etf_rank_loading","items":[]}

def kr_snapshot():
    return cached("kr",KR_SOURCE,len(KR_ETFS),kr_phase,build_kr,ttl=120)
