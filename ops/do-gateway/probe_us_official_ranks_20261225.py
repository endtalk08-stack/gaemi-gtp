"""Read-only probe of official US raw industry ranks and selected member directions."""
import json,sys,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.kiwoom_us_industries import _call,_access_token,_number,_positive_price
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
token=_access_token()
official=_call("usa10101",{"gubun":"1"},token=token).get("list",[])
time.sleep(.6)
perf=_call("usa23000",{"stex_tp":"0","inds_cd":"0"},token=token).get("result_list",[])
names={str(x.get("inds_cd")):x.get("inds_nm") for x in official if x.get("inds_cd") and x.get("inds_nm")}
rates={str(x.get("inds_cd")):_number(x.get("perf_1d")) for x in perf}
rows=sorted([{"code":k,"name":v,"rate":rates.get(k)} for k,v in names.items() if rates.get(k) is not None],key=lambda x:(-x["rate"],x["code"]))
emit("US_OFFICIAL",{"official_count":len(names),"performance_count":len(perf),"valid_count":len(rows),"missing":sorted(set(names)-{x["code"] for x in rows}),"rows":rows,
 "performance_fields":sorted(perf[0].keys()) if perf else []})
if len(rows)!=41 or not any(x["rate"] for x in rows): raise SystemExit(0)
for sector,sort_tp in [(x,"1") for x in rows[:3]]+[(x,"2") for x in rows[-1:-4:-1]]:
    time.sleep(.65)
    try:
        records=_call("usa23100",{"stex_tp":"0","sort_tp":sort_tp,"inds_cd":sector["code"]},token=token).get("result_list",[])
        stocks=[{"symbol":x.get("stk_cd"),"name":x.get("stk_nm") or x.get("stk_enm"),"rate":_number(x.get("flu_rt")),"price":_positive_price(x.get("cur_prc")),"exchange":x.get("stex_tp"),"rank":x.get("rank"),"sign":x.get("pred_pre_sig")} for x in records]
        valid=[x for x in stocks if x["symbol"] and x["name"] and x["rate"] is not None and x["price"]]
        emit("US_OFFICIAL_MEMBERS",{"sector":sector,"sort_tp":sort_tp,"count":len(records),"valid":len(valid),"first":valid[:6],"last":valid[-3:],"fields":sorted(records[0].keys()) if records else []})
    except Exception as exc: emit("US_OFFICIAL_MEMBER_ERROR",{"sector":sector,"sort_tp":sort_tp,"error":str(exc)})
