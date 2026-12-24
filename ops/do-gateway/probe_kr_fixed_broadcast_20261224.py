"""Read-only fixed Korean broadcast quote verification; no writes, no orders."""
import sys,json,re
import requests
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.kiwoom_us_quotes import issue_access_token,wait_for_us_read_slot
from backend.providers.kiwoom_kr_sectors import CODES,pages,rate,number
codes="005930 000660 009150 066570 011070 108490 277810 454910 005380 000270 012330 373220 006400 018260 064400 307950 267260 010120 298040 229640 053800 263860 093320 000500 083450 052690 034020 402340 034730 0126Z0".split()
token=issue_access_token()
wait_for_us_read_slot()
r=requests.post("https://api.kiwoom.com/api/dostk/stkinfo",headers={"authorization":"Bearer "+token,"api-id":"ka10095","Content-Type":"application/json;charset=UTF-8"},json={"stk_cd":"|".join(sorted(codes))},timeout=8,allow_redirects=False)
d=r.json()
print("FIXED_QUOTE_PROBE="+json.dumps({"status":r.status_code,"code":d.get("return_code"),"keys":list(d),"more":r.headers.get("cont-yn"),"rows":[{k:x.get(k) for k in ("stk_cd","stk_nm","cur_prc","flu_rt","pred_pre_sig","pre_sig","base_pric")} for x in d.get("atn_stk_infr",[]) if isinstance(x,dict)]},ensure_ascii=False),flush=True)
allrows=[]
for composite,(market,name,allowed) in CODES.items():
    rows=pages("ka20003",{"inds_cd":composite},token,"all_inds_idex")
    for x in rows:
        if x.get("stk_cd")==composite:print("INDEX="+json.dumps({k:x.get(k) for k in ("stk_cd","stk_nm","cur_prc","flu_rt","pre_sig","cur_prc_idx")},ensure_ascii=False),flush=True)
        if x.get("stk_cd") in allowed and rate(x,"pre_sig") is not None:allrows.append((rate(x,"pre_sig"),x["stk_cd"],market,x.get("stk_nm")))
for pct,code,market,name in sorted(allrows)[:3]:
    rows=pages("ka20002",{"mrkt_tp":market,"inds_cd":code,"stex_tp":"1"},token,"inds_stkpc")
    print("WEAK="+json.dumps({"code":code,"name":name,"pct":pct,"members":len(rows)},ensure_ascii=False),flush=True)
