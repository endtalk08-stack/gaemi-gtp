"""Read-only deployed article metadata verification, no model calls or writes."""
import sys,json,pathlib,hashlib,sqlite3,subprocess
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_macro_news as m
taxonomy=m._load_wire_taxonomy()
assert len(taxonomy.get("sectors",[]))==11 and len(taxonomy.get("themes",[]))==129
sample=m._wire_classification({"related_sectors":["정보기술"],"related_themes":["반도체","미등록"]},"Semiconductors demand",taxonomy)
assert sample["related_sectors"]==["정보기술"] and sample["related_themes"]==["반도체"]
files={}
for name in ("backend/data/industry_taxonomy_v1.json","backend/us_macro_news.py","backend/us_alpaca_private.py","backend/us_reuters_weekend.py"):
    data=pathlib.Path("/opt/gaemigtp-news/app",name).read_bytes()
    files[name]=hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest()
queues={}
for name in ("pilot.sqlite3","reuters.sqlite3"):
    path=pathlib.Path("/var/lib/gaemigtp-news/alpaca-private",name)
    if path.is_file():
        with sqlite3.connect("file:"+str(path)+"?mode=ro",uri=True,timeout=3) as db:
            queues[name]=dict(db.execute("SELECT status,count(*) FROM news GROUP BY status").fetchall())
units={}
for unit in ("gaemigtp-us-macro-news.timer","gaemigtp-alpaca-private.service","gaemigtp-us-reuters-weekend.service"):
    p=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,ExecMainStartTimestamp,UnitFileState"],capture_output=True,text=True)
    units[unit]=dict(line.split("=",1) for line in p.stdout.splitlines() if "=" in line)
print("ARTICLE_SOURCE_REGISTRY="+json.dumps({"sectors":11,"industries":129,"files":files,"queues":queues,"units":units},ensure_ascii=False),flush=True)
