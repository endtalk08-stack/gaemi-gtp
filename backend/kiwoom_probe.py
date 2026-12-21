"""Read-only symbol identity check. REST only; no websocket, orders, or token logging."""
import json
import re
import time
import requests
from backend.providers.kiwoom_us_quotes import issue_access_token, wait_for_us_read_slot

def emit(k,v):
    print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)

def read(api_id,path,body,token,next_key=None):
    headers={"authorization":"Bearer "+token,"api-id":api_id,"Content-Type":"application/json;charset=UTF-8"}
    if next_key:
        headers.update({"cont-yn":"Y","next-key":next_key})
    wait_for_us_read_slot()
    try:
        r=requests.post("https://api.kiwoom.com"+path,headers=headers,json=body,timeout=4,allow_redirects=False)
        if r.status_code!=200:
            return {"http":r.status_code},None
        data=r.json()
        if not isinstance(data,dict):
            return {"error":"response_not_object"},None
        code=str(data.get("return_code",""))
        msg=str(data.get("return_msg",""))
        m=re.search(r"\[(\d{3,5}):|CODE=(\d{3,5})",msg)
        result={"code":code if re.fullmatch(r"-?\d{1,6}",code) else "unknown",
                "detail_code":(m.group(1) or m.group(2)) if m else None}
        if code in ("0","0000"):
            result["data"]=data
        return result,r.headers.get("next-key") if r.headers.get("cont-yn")=="Y" else None
    except (requests.RequestException,ValueError) as e:
        return {"error":type(e).__name__},None

def identity(data):
    return {k:str(data.get(k) or "")[:100] for k in ("stk_cd","stex_tp","stk_nm","stk_enm","mkgb")}

def domestic_rank_metadata(token):
    """Read rank freshness only; never persist a snapshot or print prices or symbols."""
    from datetime import datetime
    from backend.broadcast_kr_popular import KST, normalize_rate, rank_timestamp
    for window, label in (("1", "1m"), ("3", "1h")):
        result, _ = read("ka00198", "/api/dostk/stkinfo", {"qry_tp": window}, token)
        data = result.pop("data", {})
        rows = data.get("item_inq_rank") or []
        stamps, valid, positions = [], 0, set()
        now = datetime.now(KST)
        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                pos = str(row.get("bigd_rank", "")).strip()
                if not re.fullmatch(r"0*(?:[1-9]|10)", pos) or int(pos) in positions:
                    continue
                positions.add(int(pos))
                try:
                    stamp = rank_timestamp(row)
                    stamps.append(stamp)
                    normalize_rate(row)
                    valid += 1
                except (TypeError, ValueError):
                    continue
        emit("KR_RANK_SESSION_CHECK", {"window": label, "observed_kst": now.isoformat(timespec="seconds"),
              "rows": len(positions), "valid_rates": valid,
              "latest_kst": max(stamps).isoformat(timespec="seconds") if stamps else None,
              "oldest_kst": min(stamps).isoformat(timespec="seconds") if stamps else None,
              "fresh_within_3m": sum(-30 <= (now - stamp).total_seconds() <= 180 for stamp in stamps), **result})

def main():
    try:
        token=issue_access_token()
    except Exception as e:
        emit("TOKEN_ERROR",type(e).__name__)
        return 1
    domestic_rank_metadata(token)
    start=time.monotonic()
    found=[]
    next_key=None
    # Official NYSE symbol list; maximum three requests, below five/minute.
    for page in range(3):
        result,next_key=read("usa10099","/api/us/stkinfo",{"stex_tp":"NY"},token,next_key)
        data=result.pop("data",{})
        rows=data.get("list") or []
        if not isinstance(rows,list):
            rows=[]
        hits=[]
        for row in rows:
            if not isinstance(row,dict):
                continue
            row=identity(row)
            if "BRK" in row["stk_cd"].upper() or "BERKSHIRE" in row["stk_enm"].upper() or "버크셔" in row["stk_nm"]:
                hits.append(row)
        found.extend(hits)
        emit("NYSE_MASTER",{"page":page+1,"rows":len(rows),"more":bool(next_key),"matches":hits,**result})
        if hits or not next_key or time.monotonic()-start>15:
            break
    candidates=list(dict.fromkeys(["BRKb","F","BRKB"]+
                    [x["stk_cd"] for x in found if x["stk_cd"]]))
    for symbol in candidates[:9]:
        if time.monotonic()-start>30:
            break
        result,_=read("usa10100","/api/us/stkinfo",{"stex_tp":"NY","stk_cd":symbol},token)
        data=result.pop("data",{})
        emit("STOCK_IDENTITY",{"requested":symbol,"identity":identity(data) if data else None,**result})
        if symbol=="F" or "BERKSHIRE" in str(data.get("stk_enm","")).upper() or "버크셔" in str(data.get("stk_nm","")):
            result,_=read("usa20100","/api/us/mrkcond",{"stex_tp":"NY","stk_cd":symbol},token)
            data=result.pop("data",{})
            emit("CURRENT_QUOTE",{"requested":symbol,"current":data.get("cur_prc"),"change_pct":data.get("flu_rt"),**result})
    return 0
if __name__=="__main__":
    raise SystemExit(main())
