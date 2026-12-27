"""Read-only broadcast quote probe; no order, writes, restart or config changes."""
import json, sys, datetime as dt
import requests
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.providers.kiwoom_us_quotes import issue_access_token, wait_for_us_read_slot
from backend.providers.kiwoom_kr_sectors import FIXED_SYMBOLS
token=issue_access_token()
def query(code,symbols):
    wait_for_us_read_slot()
    try:
        r=requests.post("https://api.kiwoom.com/api/dostk/stkinfo", headers={"authorization":"Bearer "+token,"api-id":code,"Content-Type":"application/json;charset=UTF-8"},json={"stk_cd":"|".join(symbols)},timeout=8,allow_redirects=False)
        j=r.json()
        rows=j.get("atn_stk_infr") or ([j] if code=="ka10001" and str(j.get("return_code")) in ("0","0000") else [])
        print("QUOTE_PROBE="+json.dumps({"tr":code,"requested":symbols,"http":r.status_code,"code":j.get("return_code"),"count":len(rows),"rows":[{k:x.get(k) for k in ("stk_cd","stk_nm","cur_prc","flu_rt","pred_pre_sig","base_pric","trde_qty","cntr_tm","stex_tp")} for x in rows if isinstance(x,dict)]},ensure_ascii=False),flush=True)
        return rows
    except Exception as e:
        print("QUOTE_PROBE_ERROR="+type(e).__name__,flush=True)
        return []
print("NOW_KST="+dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(),flush=True)
for suffix in ("","_NX","_AL"):
    query("ka10095",[x+suffix for x in ("005930","000660","005380")])
for suffix in ("_NX","_AL"):
    query("ka10001",["005930"+suffix])
query("ka10095",[x+"_AL" for x in sorted(FIXED_SYMBOLS)])
