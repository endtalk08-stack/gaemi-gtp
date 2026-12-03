"""Read-only: GET news/ai/us/top20 object from R2 for a preview (uses the deployed uploader's signing setup)."""
import datetime as dt, hashlib, hmac, json, sys, urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")
import backend.services.r2_news_uploader as up
src = open(up.__file__, encoding="utf-8").read()
import re
names = sorted(set(re.findall(r"os\.(?:getenv|environ\.get)\(\s*[\"']([A-Z0-9_]+)", src)))
print("ENVNAMES", names)
import os
ak = next((os.getenv(n) for n in names if "ACCESS_KEY" in n and "SECRET" not in n and os.getenv(n)), None)
sk = next((os.getenv(n) for n in names if "SECRET" in n and os.getenv(n)), None)
if not ak or not sk:
    print("NO_CREDS_IN_ENV"); sys.exit(0)
def sign(key, msg): return hmac.new(key, msg.encode(), hashlib.sha256).digest()
for key in ("news/ai/us/TOP20.json",):
    now = dt.datetime.now(dt.timezone.utc); amz = now.strftime("%Y%m%dT%H%M%SZ"); ds = now.strftime("%Y%m%d")
    host = f"{up.ACCOUNT_ID}.r2.cloudflarestorage.com"; uri = f"/{up.BUCKET}/{key}"
    ph = hashlib.sha256(b"").hexdigest()
    ch = f"host:{host}\nx-amz-content-sha256:{ph}\nx-amz-date:{amz}\n"; sh = "host;x-amz-content-sha256;x-amz-date"
    creq = f"GET\n{uri}\n\n{ch}\n{sh}\n{ph}"
    scope = f"{ds}/auto/s3/aws4_request"
    sts = f"AWS4-HMAC-SHA256\n{amz}\n{scope}\n{hashlib.sha256(creq.encode()).hexdigest()}"
    k = sign(sign(sign(sign(("AWS4" + sk).encode(), ds), "auto"), "s3"), "aws4_request")
    sig = hmac.new(k, sts.encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(f"https://{host}{uri}", headers={"x-amz-date": amz, "x-amz-content-sha256": ph,
        "Authorization": f"AWS4-HMAC-SHA256 Credential={ak}/{scope}, SignedHeaders={sh}, Signature={sig}"})
    try:
        body = urllib.request.urlopen(req, timeout=20).read().decode("utf-8")
        d = json.loads(body)
        slim = [{"symbol": i.get("symbol"), "status": i.get("status"), "keyword": i.get("keyword"), "keywords": i.get("keywords"), "lines": (i.get("lines") or [])[:1], "time": i.get("published_at") or i.get("time")} for i in d.get("items", [])]
        print("AIKEYS " + json.dumps(list(d.get("items", [{}])[0].keys()) if d.get("items") else [], ensure_ascii=False))
        print("AISLIM " + json.dumps(slim, ensure_ascii=False))
    except Exception as e:
        print("GETFAIL", key, type(e).__name__, getattr(e, "code", ""))
