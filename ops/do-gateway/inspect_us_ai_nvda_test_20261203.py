#!/usr/bin/env python3
"""Read-only verification of the single-stock AI news item stored in R2."""
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import urllib.parse
import requests
import sys

APP=Path("/opt/gaemigtp-news/app")
ENV=Path("/var/lib/gaemigtp-news/r2.env")

def load_env():
    for line in ENV.read_text(encoding="utf-8").splitlines():
        line=line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key,value=line.split("=",1)
        key=key.strip().removeprefix("export ").strip()
        value=value.strip().strip("'").strip('"')
        if key in ("R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY") and value:
            os.environ[key]=value
    if not os.environ.get("R2_ACCESS_KEY_ID") or not os.environ.get("R2_SECRET_ACCESS_KEY"):
        raise RuntimeError("r2_credentials_missing")

def get_object(key, uploader):
    now=dt.datetime.now(dt.timezone.utc)
    stamp=now.strftime("%Y%m%dT%H%M%SZ")
    day=now.strftime("%Y%m%d")
    empty=hashlib.sha256(b"").hexdigest()
    host=f"{uploader.ACCOUNT_ID}.r2.cloudflarestorage.com"
    encoded="/".join(urllib.parse.quote(p,safe="-_.~") for p in key.split("/"))
    uri=f"/{uploader.BUCKET}/{encoded}"
    ch=f"host:{host}\nx-amz-content-sha256:{empty}\nx-amz-date:{stamp}\n"
    signed="host;x-amz-content-sha256;x-amz-date"
    canonical="\n".join(("GET",uri,"",ch,signed,empty))
    scope=f"{day}/auto/s3/aws4_request"
    to_sign="\n".join(("AWS4-HMAC-SHA256",stamp,scope,hashlib.sha256(canonical.encode()).hexdigest()))
    secret=("AWS4"+os.environ["R2_SECRET_ACCESS_KEY"]).encode()
    k=uploader._sign(secret,day)
    for part in ("auto","s3","aws4_request"):
        k=uploader._sign(k,part)
    sig=hmac.new(k,to_sign.encode(),hashlib.sha256).hexdigest()
    auth=f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, SignedHeaders={signed}, Signature={sig}"
    response=requests.get(uploader.ENDPOINT+uri,headers={"Authorization":auth,"Host":host,
        "x-amz-content-sha256":empty,"x-amz-date":stamp},timeout=20)
    if response.status_code!=200:
        raise RuntimeError("r2_read_http_"+str(response.status_code))
    return response.json()

def main():
    sys.path.insert(0,str(APP))
    load_env()
    from backend.services import r2_news_uploader as uploader
    data=get_object("news/ai/us/NVDA.json",uploader)
    top=get_object("news/ai/us/TOP20.json",uploader)
    print("NVDA_STATUS="+str(data.get("status")))
    print("NVDA_STORY_COUNT="+str(len(data.get("stories") or [])))
    print("TOP20_TEST_RUN="+str(top.get("test_run")))
    print("TOP20_COMPLETE="+str(top.get("complete")))
    print("TOP20_ITEM_COUNT="+str(len(top.get("items") or [])))
    for story in data.get("stories") or []:
        print("TAG="+str(story.get("tag")))
        for line in story.get("lines") or []:
            print("LINE="+str(line))
        sources=story.get("sources") or []
        print("SOURCE_COUNT="+str(len(sources)))
        for source in sources:
            print("SOURCE_TITLE="+str(source.get("title") or ""))
            print("SOURCE_NAME="+str(source.get("source") or ""))
            print("SOURCE_PUBLISHED="+str(source.get("published_at") or ""))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
