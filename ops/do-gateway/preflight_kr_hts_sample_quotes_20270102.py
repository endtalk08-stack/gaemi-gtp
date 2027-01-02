"""One existing domestic quote batch for the owner's HTS sample; no writes."""
import sys,os,shlex,json,pathlib
sys.path.insert(0,"/opt/gaemigtp-news/app")
for line in pathlib.Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            k,v=part.split("=",1)
            if k in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(k,v)
from backend.providers.kiwoom_kr_sectors import unified_fixed_quotes
symbols=["005930","000660","032830","105560","055550","086790","000810","138040","316140","402340","028260","034730","005490","009150","066570","018260","012450","329180","011200","005380","000270","012330","034020","010120","298040","207940","068270","373220","006400","035420"]
quotes=unified_fixed_quotes(symbols=symbols)
assert set(quotes)==set(symbols)
print("KR_HTS_PREFLIGHT="+json.dumps({"count":len(quotes),"quotes":quotes},ensure_ascii=False,separators=(",",":")),flush=True)
