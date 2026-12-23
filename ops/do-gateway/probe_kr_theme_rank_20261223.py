"""One-time read-only official Kiwoom domestic theme rank probe. No writes or order calls."""
import datetime, json, re, sys, time
import requests
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.providers.kiwoom_us_quotes import issue_access_token, credentials_configured

def emit(key, value):
    print(key+"="+json.dumps(value,ensure_ascii=False),flush=True)
def rate(row):
    try:
        n=float(str(row.get("flu_rt","")).replace("%","").strip())
        sign=str(row.get("flu_sig","")).strip()
        return -abs(n) if sign in ("4","5") else abs(n) if sign in ("1","2") else 0.0 if sign=="3" else n
    except (ValueError,TypeError): return None
def request(token, api, body):
    assert api in ("ka90001","ka90002")
    response=requests.post("https://api.kiwoom.com/api/dostk/thme",headers={"authorization":"Bearer "+token,"api-id":api,"Content-Type":"application/json;charset=UTF-8"},json=body,timeout=8,allow_redirects=False)
    if response.status_code!=200:
        emit("THEME_HTTP",{"api":api,"status":response.status_code}); return {},False
    d=response.json()
    if str(d.get("return_code")) not in ("0","0000"):
        code=str(d.get("return_code",""))
        emit("THEME_API_ERROR",{"api":api,"code":code if re.fullmatch(r"-?\d{1,8}",code) else "unknown"});return {},False
    return d,response.headers.get("cont-yn")=="Y"
def main():
    if not credentials_configured():
        emit("THEME_CREDENTIALS","unavailable");return
    token=issue_access_token()
    body={"qry_tp":"0","stk_cd":"","date_tp":"1","thema_nm":"","flu_pl_amt_tp":"3","stex_tp":"3"}
    d,more=request(token,"ka90001",body)
    rows=[x for x in d.get("thema_grp",[]) if isinstance(x,dict) and rate(x) is not None]
    rows.sort(key=rate,reverse=True)
    top=rows[:3]
    emit("KIWOOM_THEME_TOP",{"as_of":datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds"),"rows":len(rows),"more":more,"top":[{"code":str(x.get("thema_grp_cd","")),"name":x.get("thema_nm"),"rate":rate(x),"members":x.get("stk_num"),"up":x.get("rising_stk_num"),"down":x.get("fall_stk_num"),"main":x.get("main_stk")} for x in top]})
    for x in top:
        code=str(x.get("thema_grp_cd","")).strip()
        if not re.fullmatch(r"\d{1,6}",code): continue
        time.sleep(2)
        d,more=request(token,"ka90002",{"date_tp":"1","thema_grp_cd":code,"stex_tp":"3"})
        rows=[v for v in d.get("thema_comp_stk",[]) if isinstance(v,dict) and rate(v) is not None and v.get("stk_nm")]
        rows.sort(key=rate,reverse=True)
        seen=set(); top3=[]
        for v in rows:
            if v.get("stk_cd") in seen: continue
            seen.add(v.get("stk_cd"))
            top3.append({"name":v.get("stk_nm"),"rate":rate(v)})
            if len(top3)>=3: break
        emit("KIWOOM_THEME_MEMBERS",{"theme":x.get("thema_nm"),"returned":len(rows),"more":more,"top":top3})
try: main()
except Exception as e: emit("KIWOOM_THEME_FAILURE",type(e).__name__)
