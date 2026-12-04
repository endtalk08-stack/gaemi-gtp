"""Read-only: KIS 금리 종합 (FHPST07020000). Uses the cached KIS token only (never issues one)."""
import json, time, urllib.parse, urllib.request
from pathlib import Path
env = {}
for f in ("/var/lib/gaemigtp-news/kis.env",):
    try:
        for line in open(f, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1); env[k.strip()] = v.strip().strip('"')
    except OSError as exc:
        print("ENV_UNREADABLE", type(exc).__name__)
key, secret = env.get("KIS_APP_KEY", ""), env.get("KIS_APP_SECRET", "")
try:
    tok = json.loads(Path("/var/lib/gaemigtp-news/kis-access-token.json").read_text())
    print("TOKEN_CACHE", "ok" if tok.get("token") else "empty", "expires_in_h", round((float(tok.get("expires_at") or 0) - time.time()) / 3600, 1))
    token = tok.get("token")
except Exception as exc:
    print("TOKEN_UNREADABLE", type(exc).__name__); token = None
print("KEYS", bool(key), bool(secret))
if key and secret and token:
    for mrkt, div in (("I", "1"), ("01", "1"), ("I", "2"), ("01", "2")):
        q = urllib.parse.urlencode({"FID_COND_MRKT_DIV_CODE": mrkt, "FID_COND_SCR_DIV_CODE": "20702",
                                    "FID_DIV_CLS_CODE": div, "FID_DIV_CLS_CODE1": ""})
        req = urllib.request.Request("https://openapi.koreainvestment.com:9443/uapi/domestic-stock/v1/quotations/comp-interest?" + q,
            headers={"authorization": "Bearer " + token, "appkey": key, "appsecret": secret, "tr_id": "FHPST07020000",
                     "custtype": "P", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.load(r)
            print("CALL", mrkt, div, "rt_cd", d.get("rt_cd"), d.get("msg1"))
            for out in ("output1", "output2"):
                for row in (d.get(out) or [])[:40]:
                    print(" ", out, row.get("bcdt_code"), row.get("hts_kor_isnm"), row.get("bond_mnrt_prpr"),
                          row.get("bond_mnrt_prdy_vrss"), row.get("stck_bsop_date"))
        except Exception as exc:
            print("CALL", mrkt, div, "error", type(exc).__name__, str(exc)[:120])
        time.sleep(1)
