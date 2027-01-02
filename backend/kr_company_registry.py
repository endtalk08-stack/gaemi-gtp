"""Register companies deterministically from KRX identity and the saved sector/industry master.

Independent of the rank collector, quote delivery and news classification.
The R2 registration book is read-only to all other jobs. No paid fallback.
"""
from __future__ import annotations

import datetime as dt
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
ROOT = Path(__file__).resolve().parent
RANK_KEY = "private/broadcast-popular/kr.json"
LEGACY_REGISTRY_KEY = "private/broadcast-popular/kr-company-profiles.json"
REGISTRY_KEY = "private/broadcast-popular/kr-company-profiles-v2.json"
MASTER_KEY = "private/industry/stock-classifications-v2.json"
TAXONOMY_PATH = ROOT / "data/industry_taxonomy_v1.json"
SOURCE = "https://kind.krx.co.kr/corpgeneral/corpList.do?method=loadInitPage"
DOWNLOAD = "https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13"
CACHE = Path("/var/lib/gaemigtp-kr-company-profiles/krx-list.json")
CODE = re.compile(r"[0-9][A-Z0-9]{5}")
HEAD = ["회사명", "시장구분", "종목코드", "업종", "주요제품", "상장일"]


class ListingTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"th", "td"} and self.row is not None:
            self.cell = []

    def handle_data(self, value):
        if self.cell is not None:
            self.cell.append(value)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def parse_listing(body):
    parser = ListingTable()
    parser.feed(body.decode("euc-kr", errors="strict") if isinstance(body, bytes) else body)
    if not parser.rows or parser.rows[0][:6] != HEAD:
        raise ValueError("krx_listing_header")
    by_name = {}
    for row in parser.rows[1:]:
        if len(row) < 6:
            continue
        name, market, ticker, industry, products, listed = row[:6]
        if market not in {"유가", "코스닥", "코넥스"} or not CODE.fullmatch(ticker):
            continue
        if not name or not industry or not products:
            continue
        if re.fullmatch(r"합병|기업인수합병|기업 인수 합병", products.replace(" ", "")):
            continue
        item = {"ticker": ticker, "name": name, "industry": industry[:160],
                "products": products[:600], "listed_at": listed}
        by_name[name] = item if name not in by_name else None
    codes = {}
    for item in by_name.values():
        if item is not None:codes[item["ticker"]] = codes.get(item["ticker"],0)+1
    return {name:item for name,item in by_name.items() if item is not None and codes[item["ticker"]]==1}


def listing(now, cache=CACHE, opener=urlopen):
    day = now.date().isoformat()
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("date") == day and len(data.get("items", {})) >= 1500:
            return data["items"]
    except (OSError, ValueError, AttributeError):
        pass
    request = Request(DOWNLOAD, headers={"User-Agent": "Mozilla/5.0", "Referer": SOURCE})
    with opener(request, timeout=15) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("krx_listing_size")
    data = parse_listing(raw)
    if len(data) < 1500:
        raise ValueError("krx_listing_incomplete")
    cache.parent.mkdir(parents=True, exist_ok=True)
    temp = cache.with_suffix(".tmp")
    temp.write_text(json.dumps({"date": day, "items": data}, ensure_ascii=False), encoding="utf-8")
    temp.replace(cache)
    return data


def taxonomy():
    return json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))


def master_index(master, tx):
    if master.get("schema_version") != 1 or not isinstance(master.get("taxonomy_version"), str):
        raise ValueError("registry_master_shape")
    sectors = {row["label"]: row["id"] for row in tx["sectors"]}
    industries = {(row["primary_sector_id"], row["label"]): row["id"] for row in tx["themes"]}
    out = {}
    for group in master["groups"]:
        sector, industry = group["sector"], group["industry"]
        sector_id = sectors.get(sector)
        industry_id = industries.get((sector_id, industry))
        if not sector_id or not industry_id:
            raise ValueError("registry_master_unknown_label")
        for code in group["KR"]:
            if not isinstance(code, str) or not CODE.fullmatch(code) or code in out:
                raise ValueError("registry_master_duplicate_or_invalid_code")
            out[code] = {"sector_id":sector_id, "sector_label":sector,
                         "theme_ids":[industry_id], "theme_labels":[industry]}
    if not out:
        raise ValueError("registry_master_empty")
    return out


def rank_names(rank, now):
    observed = dt.datetime.fromisoformat(rank["rank_as_of"]).astimezone(KST)
    if (rank.get("ok") is not True or rank.get("market") != "kr"
            or observed.date() != now.date() or not -30 <= (now - observed).total_seconds() <= 180):
        return []
    return [row["name"] for row in rank["items"][:20] if isinstance(row.get("name"), str)]


def _intro(row, previous):
    saved = previous.get("intro")
    if previous.get("ticker") == row["ticker"] and previous.get("name") == row["name"] and isinstance(saved, str) and 10 <= len(saved.strip()) <= 180 and not re.search(r"[<>\r\n]", saved):
        return saved.strip()
    products = " ".join(row["products"].split()).strip(" .")
    if len(products) > 150:
        # Never cut a word or manufacture products; the official industry name is shorter.
        products = row["industry"]
    if len(products) > 150 or re.search(r"[<>\r\n]",products): return ""
    return "주요 사업 및 제품: " + products + "."


def build_registry(listed, master, tx, now, *, legacy=None, current=None, names=None):
    index = master_index(master, tx)
    previous = dict((legacy or {}).get("items") or {})
    previous.update((current or {}).get("items") or {})
    items = {}
    # A full first registration is derived from the same authoritative listing.
    # Subsequent runs keep already verified names and add only newly observed ranks.
    if names is not None:
        items = {k:v for k,v in (current or {}).get("items",{}).items()
                 if k in index and isinstance(v,dict) and v.get("ticker")==k}
        # Apply any master correction to already registered exact codes.
        items = {code:{**row, **index[code]} for code,row in items.items()}
    for name in (listed if names is None else dict.fromkeys(names)):
        row = listed.get(name)
        if not row or row.get("name") != name:continue
        code = row.get("ticker")
        if code not in index: continue
        intro = _intro(row,previous.get(code) or {})
        if not intro:continue
        old = previous.get(code) or {}
        items[code] = {"ticker":code,"name":name,"intro":intro,**index[code],
                       "source_url":SOURCE,"registered_at":old.get("registered_at") or now.isoformat()}
    return {"ok":True,"taxonomy_version":tx["version"],"master_version":master["taxonomy_version"],
            "schema_version":2,"items":items}


def upload_registry(payload, uploader=None, put=None):
    """Write only this private domestic registry, using the existing signed R2 pattern."""
    import hashlib
    if uploader is None:
        from backend.services import r2_news_uploader as uploader
    if put is None:
        import requests
        put = requests.put
    account = str(uploader.ACCOUNT_ID)
    if not re.fullmatch(r"[a-f0-9]{32}", account) or uploader.BUCKET != "gaemigtp-news-data":
        raise ValueError("registry_storage_bucket")
    if payload.get("ok") is not True or not isinstance(payload.get("items"), dict):
        raise ValueError("registry_storage_shape")
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(body) > 2_000_000:
        raise ValueError("registry_storage_size")
    digest = hashlib.sha256(body).hexdigest()
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    day = timestamp[:8]
    uri = f"/{uploader.BUCKET}/{REGISTRY_KEY}"
    host = f"{account}.r2.cloudflarestorage.com"
    headers = {"content-type":"application/json","host":host,"x-amz-content-sha256":digest,"x-amz-date":timestamp}
    signed = ";".join(headers)
    canonical = "\n".join(("PUT",uri,"","".join(f"{k}:{v}\n" for k,v in headers.items()),signed,digest))
    scope = f"{day}/auto/s3/aws4_request"
    message = "\n".join(("AWS4-HMAC-SHA256",timestamp,scope,hashlib.sha256(canonical.encode()).hexdigest()))
    signing = ("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode()
    for part in (day,"auto","s3","aws4_request"):
        signing = uploader._sign(signing,part)
    signature = uploader._sign(signing,message).hex()
    headers["Authorization"] = f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, SignedHeaders={signed}, Signature={signature}"
    response = put(f"https://{host}{uri}",data=body,headers=headers,allow_redirects=False,timeout=10)
    if not 200 <= response.status_code < 300:
        raise RuntimeError("registry_r2_http_" + str(response.status_code))


def main(migrate=False):
    from backend.us_news_shared import read_r2_json
    now = dt.datetime.now(KST)
    tx = taxonomy()
    def optional(key):
        try:return read_r2_json(key)
        except HTTPError as exc:
            if exc.code != 404: raise
            return None
    current=optional(REGISTRY_KEY)
    if current is not None and (current.get("ok") is not True or current.get("schema_version")!=2 or not isinstance(current.get("items"),dict)):
        raise ValueError("registry_v2_invalid")
    master=read_r2_json(MASTER_KEY)
    # A corrupted partial input must not replace a verified company book.
    if len(master_index(master,tx)) < 2000:raise ValueError("registry_master_incomplete")
    names=None
    if not migrate and current:
        names=rank_names(read_r2_json(RANK_KEY),now)
        if not names:
            print("KR_COMPANY_REGISTRY=rank_stale",flush=True);return 0
        known={row["name"] for row in current["items"].values()}
        if all(name in known for name in names) and current.get("master_version")==master["taxonomy_version"]:
            print("KR_COMPANY_REGISTRY=nothing_new",flush=True);return 0
    legacy=optional(LEGACY_REGISTRY_KEY)
    result=build_registry(listing(now),master,tx,now,legacy=legacy,current=current,names=names)
    if len(result["items"]) < 1500 or (current and len(result["items"])<len(current["items"])*.90):
        raise ValueError("registry_v2_incomplete")
    if not current or result!=current:upload_registry(result)
    print("KR_COMPANY_REGISTRY="+json.dumps({"registered":len(result["items"]),"master":len(master_index(master,tx)),"model_calls":0}),flush=True)
    return 0


if __name__ == "__main__":
    import sys
    try:
        sys.exit(main(migrate="--migrate" in sys.argv))
    except Exception as exc:
        msg = str(exc)
        print("KR_COMPANY_REGISTRY_ERROR=" + (msg if re.fullmatch(r"groq_http_\d{3}|groq_key_missing|groq_incomplete|registry_r2_http_\d{3}|registry_storage_[a-z_]+|krx_listing_[a-z_]+", msg) else type(exc).__name__), flush=True)
        sys.exit(1)
