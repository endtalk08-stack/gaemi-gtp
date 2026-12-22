"""Read-only diagnosis of company registry startup; no AI and no data writes."""
import inspect, json, re, sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.kr_popular_full10_test import storage_environment
from backend import kr_company_registry as job
from backend.us_news_shared import read_r2_json
from backend.services import r2_news_uploader

def show(stage, fn):
    try:
        result=fn()
        print("REGISTRY_DIAG_"+stage+"="+json.dumps(result,ensure_ascii=False),flush=True)
        return result
    except Exception as e:
        msg=str(e)
        if not re.fullmatch(r"[a-zA-Z_0-9: .'\-]{1,150}",msg): msg=""
        print("REGISTRY_DIAG_"+stage+"_ERROR="+type(e).__name__+" "+msg,flush=True)
        return None

show("ENV",lambda: (storage_environment(), {"bucket_matches":r2_news_uploader.BUCKET=="gaemigtp-news-data"})[1])
show("TAXONOMY",lambda: {"version":job.taxonomy()[0]["version"],"seed":len(job.taxonomy()[1])})
def rank():
    raw=read_r2_json(job.RANK_KEY)
    return {"asof":raw.get("rank_as_of"),"count":len(job.rank_names(raw,job.dt.datetime.now(job.KST)))}
show("RANK",rank)
def registry():
    try: return {"exists":bool(read_r2_json(job.REGISTRY_KEY))}
    except HTTPError as e: return {"http":e.code}
show("REGISTRY",registry)
show("CACHE",lambda: {"exists":job.CACHE.is_file(),"size":job.CACHE.stat().st_size if job.CACHE.is_file() else 0})
def download():
    req=Request(job.DOWNLOAD,headers={"User-Agent":"Mozilla/5.0","Referer":job.SOURCE})
    with urlopen(req,timeout=15) as res:
        raw=res.read(8_000_001)
        print("REGISTRY_DIAG_KRX_HTTP="+str(res.status)+" bytes="+str(len(raw))+" type="+str(res.headers.get('Content-Type')),flush=True)
    rows=job.parse_listing(raw)
    return {"count":len(rows)}
show("KRX",download)
show("UPLOADER",lambda: {"signature":str(inspect.signature(r2_news_uploader.upload_file)),"validation":[line.strip() for line in inspect.getsource(r2_news_uploader.upload_file).splitlines() if any(s in line for s in ("object_key","raise ValueError"))][:20]})
