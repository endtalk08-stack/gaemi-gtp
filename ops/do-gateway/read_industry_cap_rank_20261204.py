"""Read-only: market-cap rank (R2 stocks/us/instruments.json) and trading-value rank of every
industry-map stock, to set a rule for own-news stock searches."""
import datetime as dt, hashlib, json, os, ssl, sys, urllib.parse, urllib.request
from pathlib import Path
sys.dont_write_bytecode = True
APP = Path("/opt/gaemigtp-news/app")
R2_ENV = Path("/var/lib/gaemigtp-news/r2.env")
def load_r2_environment():
    if R2_ENV.is_symlink() or not R2_ENV.is_file():
        raise RuntimeError("r2_environment_file_missing")
    for raw in R2_ENV.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY") and value:
            os.environ[key] = value
    if not os.environ.get("R2_ACCESS_KEY_ID") or not os.environ.get("R2_SECRET_ACCESS_KEY"):
        raise RuntimeError("r2_credentials_missing")

def read_r2_json(object_key, uploader):
    import requests
    now = dt.datetime.now(dt.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    empty_hash = hashlib.sha256(b"").hexdigest()
    host = f"{uploader.ACCOUNT_ID}.r2.cloudflarestorage.com"
    encoded = "/".join(urllib.parse.quote(part, safe="-_.~") for part in object_key.split("/"))
    uri = f"/{uploader.BUCKET}/{encoded}"
    canonical_headers = f"host:{host}\nx-amz-content-sha256:{empty_hash}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical = "\n".join(("GET", uri, "", canonical_headers, signed_headers, empty_hash))
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", amz_date, scope,
                          hashlib.sha256(canonical.encode("utf-8")).hexdigest()))
    key = uploader._sign(("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode("utf-8"), day)
    key = uploader._sign(key, "auto")
    key = uploader._sign(key, "s3")
    key = uploader._sign(key, "aws4_request")
    signature = hmac_sha256(key, to_sign)
    auth = (f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}")
    response = requests.get(uploader.ENDPOINT + uri, headers={
        "Authorization": auth, "Host": host, "x-amz-content-sha256": empty_hash,
        "x-amz-date": amz_date,
    }, timeout=20)
    if response.status_code != 200:
        raise RuntimeError("r2_top20_read_http_" + str(response.status_code))
    if len(response.content) > 2_000_000:
        raise RuntimeError("r2_top20_too_large")
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("items"), (list, dict)):
        raise RuntimeError("r2_top20_invalid_shape")
    return response.content, data

def hmac_sha256(key, message):
    import hmac
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()



def main():
    load_r2_environment()
    sys.path.insert(0, str(APP))
    from backend.services import r2_news_uploader as uploader
    _, inst = read_r2_json("stocks/us/instruments.json", uploader)
    items = inst["items"] if isinstance(inst["items"], list) else list(inst["items"].values())
    caps = sorted([i for i in items if isinstance(i, dict) and isinstance(i.get("market_cap_usd"), (int, float))],
                  key=lambda i: i["market_cap_usd"], reverse=True)
    cap_rank = {}
    for n, i in enumerate(caps, 1):
        cap_rank.setdefault(str(i.get("symbol") or i.get("ticker") or "").upper(), n)
    print("INSTRUMENTS", len(items), "WITH_CAP", len(caps), "FIELDS", sorted(items[0].keys())[:20])
    top = json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text(encoding="utf-8"))
    tv_rank = {str(r.get("symbol")).upper(): r.get("rank") for r in top.get("items") or []}
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",
                                 headers={"Origin": "https://gaemigtp-main.pages.dev"})
    data = json.load(urllib.request.urlopen(req, timeout=30, context=ctx))
    seen = []
    for sector in data.get("items") or []:
        for s in (sector.get("stocks") or []) + (sector.get("featured_stocks") or []):
            sym = str(s.get("symbol") or "").upper()
            if sym and sym not in seen:
                seen.append(sym)
                print("STOCK", sym, "CAP", cap_rank.get(sym, "-"), "TV", tv_rank.get(sym, "-"))
main()
