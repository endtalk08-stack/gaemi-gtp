"""Read-only KRX industry leader snapshot; the US quote path is independent."""
import datetime as dt
import json
import math
import os
from pathlib import Path
import tempfile
import re
import threading
import time
from zoneinfo import ZoneInfo

import requests
from backend.providers.kiwoom_us_quotes import issue_access_token, wait_for_us_read_slot

KST = ZoneInfo("Asia/Seoul")
URL = "https://api.kiwoom.com/api/dostk/sect"
# Actual ka20003 industry code set validated on 2026-12-23.
# Exclude composite, market-cap, style and derivative indices, and manufacturing aggregate.
CODES = {
    "001": ("0", "코스피", frozenset(f"{x:03}" for x in range(5, 22)) | {"024","025","026","028","029","030"}),
    "101": ("1", "코스닥", {"103","107","108","110","111","115","116","117","118","119","120","121","122","123","124","125","126","127","128","129","141"}),
}
CODE = re.compile(r"[0-9A-Z]{6}")
_lock = threading.Lock()
_cache = None
_cache_at = 0.0
_token = None
_token_at = 0.0
_cache_mode = None
LAST_GOOD_PATH = Path('/var/lib/gaemigtp-news/kr-sector-last-good.json')
MAX_CLOSED_AGE = dt.timedelta(days=10)

def number(value):
    if isinstance(value, bool) or value is None or not str(value).strip():
        return None
    try:
        n = float(str(value).strip().replace(",", "").replace("%", ""))
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None

def rate(row, sign_key):
    n = number(row.get("flu_rt"))
    if n is None:
        return None
    sign = str(row.get(sign_key, ""))
    if sign in ("4", "5"): return -abs(n)
    if sign in ("1", "2"): return abs(n)
    if sign == "3": return 0.0
    return n

def pages(api, body, token, field, post=requests.post):
    if api not in ("ka20003", "ka20002"):
        raise ValueError("invalid_sector_tr")
    rows, next_key, seen = [], "", set()
    for _ in range(8):
        wait_for_us_read_slot()
        result = post(URL, headers={"authorization":"Bearer "+token,"api-id":api,
            "Content-Type":"application/json;charset=UTF-8","cont-yn":"Y" if next_key else "N","next-key":next_key},
            json=body, timeout=8, allow_redirects=False)
        if result.status_code != 200: raise ValueError("sector_http_error")
        data = result.json()
        if str(data.get("return_code")) != "0" or not isinstance(data.get(field),list):
            raise ValueError("sector_api_error")
        rows.extend(x for x in data[field] if isinstance(x,dict))
        if result.headers.get("cont-yn","N").upper() != "Y":
            return rows
        next_key = result.headers.get("next-key","")
        if not next_key or next_key in seen: raise ValueError("sector_continuation_invalid")
        seen.add(next_key)
    raise ValueError("sector_continuation_limit")

def krx300_quote(token, post=requests.post):
    # ka10101 market 7 confirmed code 771 is KRX300 (2026-12-24).
    # ka20001 market 7 / 771 returned a nonzero index and signed daily rate.
    wait_for_us_read_slot()
    response = post(URL, headers={"authorization":"Bearer "+token,"api-id":"ka20001",
        "Content-Type":"application/json;charset=UTF-8"},
        json={"mrkt_tp":"7","inds_cd":"771"},timeout=8,allow_redirects=False)
    if response.status_code != 200: return None
    data = response.json()
    if not isinstance(data,dict) or str(data.get("return_code")) not in ("0","0000"):
        return None
    price = number(data.get("cur_prc"))
    if price is None or price == 0: return None
    return rate(data,"pred_pre_sig")


# Fixed broadcast representatives. Classification is presentation-only, not
# the official KRX universe or the company/news taxonomy.
FIXED_SYMBOLS = frozenset(("005930","000660","009150","066570","011070",
    "108490","277810","454910","005380","000270","012330","373220","006400",
    "018260","064400","307950","267260","010120","298040","015760",
    "053800","0091L0","093320","000500","083450","052690","034020",
    "402340","034730","003550"))

# A single verified weekly selection is read locally; quote requests still contain exactly 30 symbols.
CENTER_REP_PATH = Path("/var/lib/gaemigtp-news/kr-center-representatives.json")
CENTER_GROUP_COUNTS = (
    ("반도체",2),("전자부품·디스플레이",3),("로봇·자동화",3),("자동차·모빌리티",3),
    ("2차전지",2),("AI·소프트웨어",3),("전력·전기설비",4),("사이버보안",2),
    ("데이터센터 인프라",3),("원자력",2),("지주회사",3)
)

def center_representatives(path=None):
    """Reject incomplete, duplicate or unsorted selections; no remote reads."""
    if path is None:
        from backend.providers.sector_map_registry import korean_selection, korean_hts_presentation
        selected=korean_hts_presentation() or korean_selection()
        if selected:return selected
    try:
        p = path or CENTER_REP_PATH
        if p.stat().st_size > 64000: return None
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("version") != 1 or not isinstance(d.get("as_of"),str) or not d["as_of"]: return None
        rows=d.get("groups")
        if not isinstance(rows,list) or len(rows)!=len(CENTER_GROUP_COUNTS):return None
        seen=set()
        for row,(label,count) in zip(rows,CENTER_GROUP_COUNTS):
            if not isinstance(row,dict) or row.get("label")!=label:return None
            stocks=row.get("stocks")
            if not isinstance(stocks,list) or len(stocks)!=count:return None
            prev=float("inf")
            for s in stocks:
                if not isinstance(s,dict):return None
                code=s.get("ticker");name=s.get("name");cap=s.get("market_cap")
                if not isinstance(code,str) or not re.fullmatch(r"[0-9][A-Z0-9]{5}",code) or code in seen:return None
                if not isinstance(name,str) or not name.strip() or len(name)>80:return None
                if not isinstance(cap,(int,float)) or isinstance(cap,bool) or not math.isfinite(cap) or not 0<cap<=prev:return None
                seen.add(code);prev=cap
        return d if len(seen)==30 else None
    except (OSError,ValueError,TypeError,AttributeError):return None

def center_selection_key(selection):
    return tuple(tuple(s["ticker"] for s in group["stocks"]) for group in selection["groups"]) if selection else ()

def fixed_quotes(token, post=requests.post):
    wait_for_us_read_slot()
    response = post("https://api.kiwoom.com/api/dostk/stkinfo",
        headers={"authorization":"Bearer "+token,"api-id":"ka10095",
                 "Content-Type":"application/json;charset=UTF-8"},
        json={"stk_cd":"|".join(sorted(FIXED_SYMBOLS))},timeout=8,allow_redirects=False)
    if response.status_code != 200: raise ValueError("fixed_quote_http")
    payload = response.json()
    rows = payload.get("atn_stk_infr")
    if str(payload.get("return_code")) not in ("0","0000") or not isinstance(rows,list):
        raise ValueError("fixed_quote_api")
    quotes = {}
    for row in rows:
        if not isinstance(row,dict): continue
        code = str(row.get("stk_cd","")).strip()
        price = number(row.get("cur_prc"))
        pct = rate(row,"pred_pre_sig")
        if code in FIXED_SYMBOLS and price and pct is not None:
            quotes[code] = {"price":abs(price),"change_pct":pct}
    if not quotes or all(q["change_pct"] == 0 for q in quotes.values()):
        raise ValueError("fixed_quote_reset")
    return quotes

def leaders(token, request_pages=pages, now=None, request_krx300=krx300_quote,
            dashboard=False, request_fixed=fixed_quotes, center_only=False, expected_fixed_symbols=None,
            benchmarks_only=False):
    now = now or dt.datetime.now(KST)
    sectors = []
    benchmarks = {"kospi":{"id":"kospi","change_pct":None},
        "kosdaq":{"id":"kosdaq","change_pct":None},
        "krx300":{"id":"krx300","change_pct":None}}
    for composite,(market,market_name,codes) in CODES.items():
        rows = request_pages("ka20003", {"inds_cd":composite},token,"all_inds_idex")
        unique = {}
        for row in rows:
            code = str(row.get("stk_cd","")).strip()
            name = str(row.get("stk_nm","")).strip()
            change = rate(row,"pre_sig")
            if code == composite and change is not None:
                expected = "종합(KOSPI)" if composite == "001" else "종합(KOSDAQ)"
                if name == expected:
                    bench = benchmarks["kospi" if composite == "001" else "kosdaq"]
                    bench["change_pct"] = change
                    p = number(row.get("cur_prc"))
                    if p: bench["price"] = abs(p)
            if re.sub(r"\s+", "", name).upper() == "KRX300" and change is not None:
                benchmarks["krx300"]["change_pct"] = change
            if code in codes and name and change is not None:
                unique[code] = {"code":code,"name":name.replace("/", "·"),"market_name":market_name,
                    "market":market,"change_pct":change}
        if not benchmarks_only and set(unique) != set(codes):
            raise ValueError("sector_index_incomplete")
        sectors.extend(unique.values())
    if benchmarks_only:
        return {"benchmarks":list(benchmarks.values())}
    if not center_only and benchmarks["krx300"]["change_pct"] is None:
        # Rollback/legacy official layout alone still uses the third index.
        # The current ETF-center layout displays only KOSPI and KOSDAQ.
        try:
            change = request_krx300(token)
            if isinstance(change,(int,float)) and not isinstance(change,bool) and math.isfinite(change):
                benchmarks["krx300"]["change_pct"] = change
        except Exception:
            pass
    if center_only:
        quotes=request_fixed(token)
        if set(quotes)!=set(expected_fixed_symbols if expected_fixed_symbols is not None else FIXED_SYMBOLS):
            raise ValueError("fixed_quote_incomplete")
        return {"benchmarks":list(benchmarks.values()),"fixed_quotes":quotes,
                "fixed_quotes_as_of":now.isoformat(timespec="seconds")}
    # Rank the complete 44 official industry indices, including signed returns.
    # Do not substitute a low positive industry as a negative one.
    # Kiwoom resets every industry before the opening; zeroing the complete
    # universe is not a new ranked session. Do not request ranked members or
    # replace the last verified snapshot with this placeholder response.
    if sectors and all(s['change_pct']==0 for s in sectors):
        raise ValueError('sector_all_zero_reset')
    ranked = sorted(sectors,key=lambda s:(-s["change_pct"],s["code"]))
    if len(ranked) != 44: raise ValueError("sector_index_incomplete")
        # Keep the old four-rank contract intact for existing clients.
    sectors = ranked[:3] + ranked[-1:]
    weak = ranked[-2:-4:-1] if dashboard else []
    def populate(i,s):
        stocks = request_pages("ka20002", {"mrkt_tp":s["market"],"inds_cd":s["code"],"stex_tp":"1"},
            token,"inds_stkpc")
        if not stocks: raise ValueError("sector_members_empty")
        unique = {}
        for stock in stocks:
            code = str(stock.get("stk_cd","")).strip()
            name = str(stock.get("stk_nm","")).strip()
            change = rate(stock,"pred_pre_sig")
            price = number(stock.get("cur_prc"))
            if CODE.fullmatch(code) and name and change is not None and price and not re.search(r"스팩|SPAC|기업인수목적",name,re.I):
                unique[code] = {"symbol":code,"name":name,"change_pct":change}
        s["stocks"] = sorted(unique.values(),key=lambda x:((x["change_pct"] if i>=42 else -x["change_pct"]),x["symbol"]))[:3]
        s["rank"]=i
        del s["market"]
    for i,s in zip((1,2,3,44),sectors):
        populate(i,s)
    extras = {}
    if dashboard:
        try:
            for i,s in zip((43,42),weak):
                populate(i,s)
            extras["weak_items"] = [sectors[-1],*weak]
            extras["weak_items_as_of"] = now.isoformat(timespec="seconds")
        except Exception:
            pass
        try:
            extras["fixed_quotes"] = request_fixed(token)
            extras["fixed_quotes_as_of"] = now.isoformat(timespec="seconds")
        except Exception:
            pass
    mode = "live" if now.weekday()<5 and (9,0)<=(now.hour,now.minute)<(15,31) else "closed"
    return {"ok":True,"market":"kr","source":"kiwoom:ka20003+ka20002","as_of":now.isoformat(timespec="seconds"),
        "mode":mode,"stale":False,"layout_version":2,"sector_count":44,
        "benchmarks":list(benchmarks.values()),"items":sectors,**extras}

def verified_snapshot(data, now):
    """Reject incomplete, reset, future or excessively stale persisted rows."""
    try:
        if (data.get("ok") is not True or data.get("market") != "kr" or
            data.get("source") != "kiwoom:ka20003+ka20002" or
            data.get("layout_version") != 2 or data.get("sector_count") != 44 or
            data.get("mode") not in ("live","closed")):
            return False
        observed = dt.datetime.fromisoformat(data["as_of"])
        if not dt.timedelta(0) <= now - observed <= MAX_CLOSED_AGE: return False
        rows=data["items"]
        if [x["rank"] for x in rows] != [1,2,3,44]: return False
        if not all(isinstance(x["name"],str) and isinstance(x["code"],str) and
                   isinstance(x["market_name"],str) and number(x["change_pct"]) is not None and
                   isinstance(x["stocks"],list) and len(x["stocks"])<=3 and
                   all(isinstance(y["name"],str) and CODE.fullmatch(y["symbol"]) and
                       number(y["change_pct"]) is not None for y in x["stocks"]) for x in rows):
            return False
        if all(x["change_pct"]==0 for x in rows): return False
        bench=data["benchmarks"]
        return (len(bench)==3 and {x["id"] for x in bench}=={"kospi","kosdaq","krx300"} and
                all(x["change_pct"] is None or number(x["change_pct"]) is not None for x in bench))
    except (KeyError,TypeError,ValueError,AttributeError):
        return False


def load_last_good(now):
    try:
        if LAST_GOOD_PATH.stat().st_size > 256000: return None
        saved=json.loads(LAST_GOOD_PATH.read_text(encoding="utf-8"))
        return saved if verified_snapshot(saved,now) else None
    except (OSError,ValueError,TypeError):
        return None


def save_last_good(data):
    """Keep the last successful read across restarts; atomically replace one file."""
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=LAST_GOOD_PATH.parent,
                                        prefix=".kr-sector-",delete=False) as fp:
            tmp=Path(fp.name)
            json.dump(data,fp,ensure_ascii=False,separators=(",",":"))
        os.replace(tmp,LAST_GOOD_PATH)
    except OSError:
        pass
    finally:
        if tmp is not None:
            try: tmp.unlink(missing_ok=True)
            except OSError: pass


def snapshot():
    global _cache,_cache_at,_cache_mode,_token,_token_at
    now = dt.datetime.now(KST)
    live = now.weekday()<5 and (9,0)<=(now.hour,now.minute)<(15,31)
    preopen = now.weekday()>=5 or (now.hour,now.minute)<(9,0)
    ttl = 60 if live else 1800
    mode = "live" if live else "closed"
    with _lock:
        if _cache is None:
            _cache=load_last_good(now)
        if _cache is not None and not verified_snapshot(_cache,now):
            _cache=None
        # The overnight reset must not re-rank the previous close or rewrite its
        # observation timestamp. No new Kiwoom call is needed before opening.
        if preopen and _cache is not None:
            return dict(_cache,mode="closed",stale=_cache.get("mode")!="closed" or _cache.get("stale",False))
        if _cache is not None and _cache_mode==mode and time.monotonic()-_cache_at<ttl:
            return _cache
        try:
            if not _token or time.monotonic()-_token_at>21600:
                _token=issue_access_token();_token_at=time.monotonic()
            result=leaders(_token,now=now,dashboard=True)
            if not verified_snapshot(result,now):
                raise ValueError("sector_snapshot_invalid")
        except Exception as exc:
            if str(exc)!="sector_all_zero_reset": _token=None
            if _cache is not None:
                # Preserve actual observation time and previous session mode.
                _cache=dict(_cache,stale=True);_cache_at=time.monotonic();_cache_mode=mode
                return _cache
            return {"ok":False,"error":"kr_sector_unavailable","items":[]}
        # A transient optional read failure must not make the fixed map jump
        # back to the legacy layout. Retain the prior verified extras, mark
        # their age separately and preserve the official rank contract.
        if _cache:
            for key in ("fixed_quotes","weak_items"):
                if key not in result and key in _cache:
                    result[key]=_cache[key]
                    result[key+"_as_of"]=_cache.get(key+"_as_of",_cache["as_of"])
                    result["dashboard_stale"]=True
        _cache=result;_cache_at=time.monotonic();_cache_mode=mode
        save_last_good(result)
        return result

# Separate broadcast center cache, avoiding all six old ka20002 member calls.
_center_cache=None
_center_key=None
_center_at=0.0
_center_benchmark_at=None
_center_benchmark_key=None
_center_benchmark_cache=None
CENTER_STOCK_TTL=30

def center_quote_phase(now):
    """Domestic stock quotes follow the full 08:00–20:00 session, not ETFs."""
    from backend.providers.broadcast_etf_ranks import KR_HOLIDAYS
    t=now.astimezone(KST)
    day=t.date()
    def trading(d):
        return d.weekday()<5 and d.isoformat() not in KR_HOLIDAYS
    live=trading(day) and (8,0)<=(t.hour,t.minute)<(20,0)
    if not trading(day) or (t.hour,t.minute)<(8,0):
        day-=dt.timedelta(days=1)
        while not trading(day):
            day-=dt.timedelta(days=1)
    return ("live" if live else "close",day.isoformat())


def unified_fixed_quotes(credentials=None, request=None, symbols=None):
    """One existing KIS batch, UN=KRX+NXT, for the selected 30 symbols."""
    from backend.providers.broadcast_etf_ranks import auth, read, signed
    credentials=credentials or auth()
    request=request or read
    symbols=FIXED_SYMBOLS if symbols is None else frozenset(symbols)
    if len(symbols)!=30:raise ValueError("center_selection_size")
    params={}
    for i,symbol in enumerate(sorted(symbols),1):
        params.update({f"FID_COND_MRKT_DIV_CODE_{i}":"UN",f"FID_INPUT_ISCD_{i}":symbol})
    payload=request("/uapi/domestic-stock/v1/quotations/intstock-multprice",
                    "FHKST11300006",params,credentials)
    quotes={}
    valid_volume=False
    for row in payload.get("output",[]):
        if not isinstance(row,dict):
            continue
        code=str(row.get("inter_shrn_iscd","")).strip()
        price=number(row.get("inter2_prpr"))
        base=number(row.get("inter2_prdy_clpr"))
        pct=signed(row.get("prdy_ctrt"),row.get("prdy_vrss_sign"))
        if code not in symbols or code in quotes or not price or not base or min(price,base)<=0 or pct is None:
            continue
        if abs((price/base-1)*100-pct)>.025:
            continue
        valid_volume=valid_volume or (number(row.get("acml_vol")) or 0)>0
        quotes[code]={"price":price,"change_pct":pct}
    if set(quotes)!=set(symbols) or not valid_volume:
        raise ValueError("unified_fixed_quote_incomplete_or_reset")
    return quotes


def center_stocks_snapshot():
    """Only the selected 30 representative stocks, one batch per 30 seconds."""
    global _center_cache,_center_at,_center_key
    from backend.providers.broadcast_etf_ranks import kr_phase
    now=dt.datetime.now(KST)
    phase=center_quote_phase(now)
    with _lock:
        selection=center_representatives()
        if not selection and (_center_cache or {}).get('fixed_groups'):
            selection={'groups':_center_cache['fixed_groups'],'as_of':_center_cache['fixed_selection_as_of']}
        selection_key=center_selection_key(selection)
        symbols=frozenset(code for group in selection_key for code in group) if selection_key else FIXED_SYMBOLS
        key=(phase,kr_phase(now),selection_key)
        ttl=60 if (_center_cache or {}).get("dashboard_stale") else CENTER_STOCK_TTL if phase[0]=="live" else 1800
        if _center_cache is not None and _center_key==key and time.monotonic()-_center_at<ttl:
            return _center_cache
        if _center_cache is None:
            old=load_last_good(now)
            if old and set(old.get("fixed_quotes",{}))==set(FIXED_SYMBOLS):
                _center_cache={k:old[k] for k in ("benchmarks","fixed_quotes","fixed_quotes_as_of") if k in old}
        previous=_center_cache or {}
        try:
            quotes=unified_fixed_quotes(symbols=symbols) if selection else unified_fixed_quotes()
        except Exception:
            if selection and selection.get('view')=='hts-cap30-presentation':
                # Keep the verified HTS sample membership even if a holiday quote batch fails.
                # Never copy a percentage from a different ticker or refill from another roster.
                quotes={code:q for code,q in previous.get('fixed_quotes',{}).items() if code in symbols}
                _center_cache={**previous,'fixed_quotes':quotes,'fixed_groups':selection['groups'],'fixed_selection_as_of':selection['as_of'],'fixed_selection_view':selection['view'],'dashboard_stale':True,'fixed_quotes_mode':phase[0]}
            else:
                if not previous:raise
                _center_cache={**previous,"dashboard_stale":True,"fixed_quotes_mode":phase[0]}
            _center_at=time.monotonic();_center_key=key
            return _center_cache
        _center_cache={"fixed_quotes":quotes,
                       "fixed_quotes_as_of":now.isoformat(timespec="seconds"),
                       "fixed_quotes_source":"kis:intstock-multprice:UN","fixed_quotes_mode":phase[0],
                       **({"benchmarks":previous["benchmarks"]} if "benchmarks" in previous else {})}
        if selection:
            _center_cache.update(fixed_groups=selection['groups'],fixed_selection_as_of=selection['as_of'])
            if selection.get('view'):_center_cache['fixed_selection_view']=selection['view']
        _center_at=time.monotonic();_center_key=key
        return _center_cache


def center_indices_snapshot():
    """Independent KOSPI/KOSDAQ cache; never requests ETF members or stock prices."""
    global _center_benchmark_at,_center_benchmark_key,_center_benchmark_cache,_token,_token_at
    from backend.providers.broadcast_etf_ranks import kr_phase
    now=dt.datetime.now(KST)
    phase=kr_phase(now)
    with _lock:
        old=_center_benchmark_cache
        if old is None:
            last=(_center_cache or {})
            if not last.get("benchmarks"):
                last=load_last_good(now) or {}
            if last.get("benchmarks"):
                old={"benchmarks":last["benchmarks"],"as_of":last.get("as_of") or last.get("fixed_quotes_as_of") or "",
                     "session_date":last.get("session_date") or "", "dashboard_stale":True}
        benchmarks=(old or {}).get("benchmarks",[])
        benchmark_ok=all(any(x.get("id")==i and x.get("change_pct") is not None for x in benchmarks)
                         for i in ("kospi","kosdaq"))
        due=(_center_benchmark_at is None or time.monotonic()-_center_benchmark_at>=60 or _center_benchmark_key!=phase)
        close_refresh=(now.hour,now.minute)>=(15,30) and _center_benchmark_key!=phase
        retry_close=(phase[0]=="close" and (now.hour,now.minute)>=(15,30) and (old or {}).get("dashboard_stale") and due)
        if ((phase[0]=="live" or not benchmark_ok) and due) or close_refresh or retry_close:
            _center_benchmark_at=time.monotonic();_center_benchmark_key=phase
            try:
                if not _token or time.monotonic()-_token_at>21600:
                    _token=issue_access_token();_token_at=time.monotonic()
                result=leaders(_token,now=now,benchmarks_only=True)
                benchmarks=result["benchmarks"]
                if not all(any(x.get("id")==i and x.get("change_pct") is not None for x in benchmarks) for i in ("kospi","kosdaq")):
                    raise ValueError("center_benchmarks_missing")
                old={"benchmarks":benchmarks,"as_of":now.isoformat(timespec="seconds"),"session_date":phase[1]}
            except Exception:
                if old is None:raise
                old={**old,"dashboard_stale":True}
        if old is None:
            raise ValueError("center_benchmarks_missing")
        _center_benchmark_cache=old
        return old


def center_snapshot():
    # Backwards compatibility for existing viewers/tools. New consumers choose
    # only the part they need; both paths share the same process caches.
    stocks=center_stocks_snapshot()
    try:
        indices=center_indices_snapshot()
        benchmarks=indices["benchmarks"]
    except Exception:
        benchmarks=stocks.get("benchmarks", [{"id":i,"change_pct":None} for i in ("kospi","kosdaq","krx300")])
    return {**stocks,"benchmarks":benchmarks}

if __name__=="__main__":
    result=snapshot()
    print("KR_SECTOR_SNAPSHOT="+json.dumps(result,ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.get("ok") else 1)
