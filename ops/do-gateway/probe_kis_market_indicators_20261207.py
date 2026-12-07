"""Read-only KIS index/treasury availability check. Never prints credentials."""
import datetime as dt, json, os, sys, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.kis_night_futures_feed import get_access_token, REST_BASE
# Same credential file already used by the live quote service; no key is logged.
import shlex
try:
    for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        parts=shlex.split(line, comments=True)
        for part in parts:
            if "=" in part:
                name,value=part.split("=",1)
                if name in ("KIS_APP_KEY","KIS_APP_SECRET"): os.environ.setdefault(name,value)
except (OSError, ValueError):
    pass
key, secret = os.getenv("KIS_APP_KEY","").strip(), os.getenv("KIS_APP_SECRET","").strip()
print("KIS_CREDENTIALS_PRESENT=" + str(bool(key and secret)))
if not key or not secret:
    raise SystemExit(0)
try:
    token = get_access_token(key, secret)
except Exception as exc:
    print("KIS_AUTH_ERROR=" + type(exc).__name__)
    raise SystemExit(0)
today = dt.datetime.now(dt.timezone.utc).date()
for market, symbol in [("N","PSOX"),("I","BY0202")]:
    params = {"FID_COND_MRKT_DIV_CODE":market,"FID_INPUT_ISCD":symbol,
              "FID_INPUT_DATE_1":(today-dt.timedelta(days=10)).strftime("%Y%m%d"),
              "FID_INPUT_DATE_2":today.strftime("%Y%m%d"),"FID_PERIOD_DIV_CODE":"D"}
    req = urllib.request.Request(REST_BASE+"/uapi/overseas-price/v1/quotations/inquire-daily-chartprice?"+urllib.parse.urlencode(params),
        headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":"FHKST03030100","custtype":"P"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response: data=json.load(response)
        output=data.get("output1") or {}
        fields=("ovrs_nmix_prpr","prdy_ctrt","ovrs_nmix_prdy_clpr","stck_prpr","hts_kor_isnm","stck_shrn_iscd")
        rows=data.get("output2") or []
        safe=[{k:v for k,v in row.items() if k in ("stck_bsop_date","ovrs_nmix_clpr","ovrs_nmix_oprc","ovrs_nmix_hgpr","ovrs_nmix_lwpr")} for row in rows[:3]]
        print(json.dumps({"symbol":symbol,"rt_cd":data.get("rt_cd"),"msg_cd":data.get("msg_cd"),"output1":{k:output[k] for k in fields if k in output},"rows":safe},ensure_ascii=False))
    except Exception as exc: print(json.dumps({"symbol":symbol,"error":type(exc).__name__}))
