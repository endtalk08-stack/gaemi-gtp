"""Read-only deployed sector storage contract test. No actual R2 PUT, AI or service start."""
import datetime as dt
import hashlib
import pathlib
import sys
from unittest.mock import patch

APP=pathlib.Path("/opt/gaemigtp-news/app")
sys.path.insert(0,str(APP))
from backend import kr_sector_why_up as m
from backend.services import r2_news_uploader as uploader

class Response:
    status_code=200
    status=200
    ok=True
    reason="OK"
    text=""
    content=b""
    headers={}
    def getcode(self): return 200
    def read(self,*a,**kw): return b""
    def json(self): return {}
    def raise_for_status(self): return None
    def __enter__(self): return self
    def __exit__(self,*a): return False

calls=[]
def req(session,method,url,*args,**kwargs):
    if method.upper()!="PUT": raise AssertionError("unexpected request")
    calls.append(str(url))
    return Response()

def ureq(request,*args,**kwargs):
    if request.get_method()!="PUT": raise AssertionError("unexpected request")
    calls.append(str(request.full_url))
    return Response()

day="2026-12-30"
statekey="private/broadcast-popular/kr-sector-why-up-"+day+".json"
state={"version":1,"day":day,"slots":{},"attempted":{}}
public={"ok":True,"version":1,"publication_enabled":True,"items":[{"id":"kr-sector-why-up-2026-12-30-14-091160","market":"kr"}]}
m.common.storage_environment()
# Real uploader validation, signing and path selection; network transport mocked.
with patch("requests.sessions.Session.request",req),patch("urllib.request.urlopen",ureq),patch("socket.create_connection",side_effect=AssertionError("network forbidden")),patch("socket.socket.connect",side_effect=AssertionError("network forbidden")):
    m.write_sector_json(state,statekey)
    assert len(calls)==1 and calls[-1].endswith("/"+statekey),calls
    m.write_sector_json(public,m.PUBLIC_KEY)
    assert len(calls)==2 and calls[-1].endswith("/"+m.PUBLIC_KEY),calls
    for bad in ("private/broadcast-popular/kr.json","news/stocks/us/SECTOR_WHY_UP.json"):
        try: m.write_sector_json(state,bad)
        except ValueError: pass
        else: raise AssertionError("unexpected key allowed")
    try: m.write_sector_json({**public,"items":[{"id":"us-sector-why-up-1","market":"us"}]},m.PUBLIC_KEY)
    except ValueError: pass
    else: raise AssertionError("wrong market allowed")
    assert len(calls)==2
assert m.run.__kwdefaults__["write"] is m.write_sector_json
p=(APP/"backend/kr_sector_why_up.py").read_bytes()
print("KR_SECTOR_STORAGE_BACKEND_BLOB="+hashlib.sha1(("blob "+str(len(p))).encode()+bytes([0])+p).hexdigest(),flush=True)
print("KR_SECTOR_STORAGE_VERIFY_PASS private=exact public=exact actual_put=0 ai=0",flush=True)
