"""Read-only KRX industry leader snapshot; the US quote path is independent."""
import datetime as dt
import json
import math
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

def leaders(token, request_pages=pages, now=None):
    now = now or dt.datetime.now(KST)
    sectors = []
    for composite,(market,market_name,codes) in CODES.items():
        rows = request_pages("ka20003", {"inds_cd":composite},token,"all_inds_idex")
        unique = {}
        for row in rows:
            code = str(row.get("stk_cd","")).strip()
            name = str(row.get("stk_nm","")).strip()
            change = rate(row,"pre_sig")
            if code in codes and name and change is not None:
                unique[code] = {"code":code,"name":name.replace("/", "·"),"market_name":market_name,
                    "market":market,"change_pct":change}
        if set(unique) != set(codes):
            raise ValueError("sector_index_incomplete")
        sectors.extend(unique.values())
    # Each official exchange index is kept separate: do not average unrelated indices.
    sectors = sorted((s for s in sectors if s["change_pct"]>0),
        key=lambda s:(-s["change_pct"],s["code"]))[:5]
    for i,s in enumerate(sectors,1):
        stocks = request_pages("ka20002", {"mrkt_tp":s["market"],"inds_cd":s["code"],"stex_tp":"1"},
            token,"inds_stkpc")
        if not stocks: raise ValueError("sector_members_empty")
        unique = {}
        for stock in stocks:
            code = str(stock.get("stk_cd","")).strip()
            name = str(stock.get("stk_nm","")).strip()
            change = rate(stock,"pred_pre_sig")
            price = number(stock.get("cur_prc"))
            if CODE.fullmatch(code) and name and change is not None and change>0 and price and not re.search(r"스팩|SPAC|기업인수목적",name,re.I):
                unique[code] = {"symbol":code,"name":name,"change_pct":change}
        s["stocks"] = sorted(unique.values(),key=lambda x:(-x["change_pct"],x["symbol"]))[:3]
        s["rank"]=i
        del s["market"]
    mode = "live" if now.weekday()<5 and (9,0)<=(now.hour,now.minute)<(15,31) else "closed"
    return {"ok":True,"market":"kr","source":"kiwoom:ka20003+ka20002","as_of":now.isoformat(timespec="seconds"),
        "mode":mode,"stale":False,"items":sectors}

def snapshot():
    global _cache,_cache_at,_token,_token_at
    now = dt.datetime.now(KST)
    live = now.weekday()<5 and (9,0)<=(now.hour,now.minute)<(15,31)
    ttl = 60 if live else 1800
    mode = "live" if live else "closed"
    with _lock:
        if _cache is not None and _cache["mode"]==mode and time.monotonic()-_cache_at<ttl:
            return _cache
        try:
            if not _token or time.monotonic()-_token_at>21600:
                _token=issue_access_token();_token_at=time.monotonic()
            result=leaders(_token,now=now)
        except Exception:
            _token=None
            return dict(_cache,stale=True) if _cache is not None else {"ok":False,"error":"kr_sector_unavailable","items":[]}
        _cache=result;_cache_at=time.monotonic()
        return result

if __name__=="__main__":
    result=snapshot()
    print("KR_SECTOR_SNAPSHOT="+json.dumps(result,ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.get("ok") else 1)
