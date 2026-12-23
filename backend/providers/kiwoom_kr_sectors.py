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


def leaders(token, request_pages=pages, now=None, request_krx300=krx300_quote):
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
                    benchmarks["kospi" if composite == "001" else "kosdaq"]["change_pct"] = change
            if re.sub(r"\s+", "", name).upper() == "KRX300" and change is not None:
                benchmarks["krx300"]["change_pct"] = change
            if code in codes and name and change is not None:
                unique[code] = {"code":code,"name":name.replace("/", "·"),"market_name":market_name,
                    "market":market,"change_pct":change}
        if set(unique) != set(codes):
            raise ValueError("sector_index_incomplete")
        sectors.extend(unique.values())
    if benchmarks["krx300"]["change_pct"] is None:
        # A third-index outage must not hide the official 44-industry ranking.
        try:
            change = request_krx300(token)
            if isinstance(change,(int,float)) and not isinstance(change,bool) and math.isfinite(change):
                benchmarks["krx300"]["change_pct"] = change
        except Exception:
            pass
    # Rank the complete 44 official industry indices, including signed returns.
    # Do not substitute a low positive industry as a negative one.
    # Kiwoom resets every industry before the opening; zeroing the complete
    # universe is not a new ranked session. Do not request ranked members or
    # replace the last verified snapshot with this placeholder response.
    if sectors and all(s['change_pct']==0 for s in sectors):
        raise ValueError('sector_all_zero_reset')
    ranked = sorted(sectors,key=lambda s:(-s["change_pct"],s["code"]))
    if len(ranked) != 44: raise ValueError("sector_index_incomplete")
    sectors = ranked[:3] + ranked[-1:]
    for i,s in zip((1,2,3,44), sectors):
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
        s["stocks"] = sorted(unique.values(),key=lambda x:((x["change_pct"] if i==44 else -x["change_pct"]),x["symbol"]))[:3]
        s["rank"]=i
        del s["market"]
    mode = "live" if now.weekday()<5 and (9,0)<=(now.hour,now.minute)<(15,31) else "closed"
    return {"ok":True,"market":"kr","source":"kiwoom:ka20003+ka20002","as_of":now.isoformat(timespec="seconds"),
        "mode":mode,"stale":False,"layout_version":2,"sector_count":44,
        "benchmarks":list(benchmarks.values()),"items":sectors}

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
            result=leaders(_token,now=now)
            if not verified_snapshot(result,now):
                raise ValueError("sector_snapshot_invalid")
        except Exception as exc:
            if str(exc)!="sector_all_zero_reset": _token=None
            if _cache is not None:
                # Preserve actual observation time and previous session mode.
                _cache=dict(_cache,stale=True);_cache_at=time.monotonic();_cache_mode=mode
                return _cache
            return {"ok":False,"error":"kr_sector_unavailable","items":[]}
        _cache=result;_cache_at=time.monotonic();_cache_mode=mode
        save_last_good(result)
        return result

if __name__=="__main__":
    result=snapshot()
    print("KR_SECTOR_SNAPSHOT="+json.dumps(result,ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.get("ok") else 1)
