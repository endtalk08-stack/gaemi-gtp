"""Read-only verify deployed TOP100 source files and local ranking snapshots."""
import hashlib, json
from pathlib import Path

APP=Path("/opt/gaemigtp-news/app")
DATA=Path("/var/lib/gaemigtp-news")
EXPECTED={
 "backend/providers/kiwoom_us_rankings.py":"ac758f3b412bb29af5d2f00573c0ba11b6aac996",
 "backend/kiwoom_us_value_collector.py":"e347df173ae3bc0edd2303b4b03e012caf0ac8f2",
}
BACKUP={
 "backend/providers/kiwoom_us_rankings.py":"2691327c7b8412cc963a5707b7025e4f12c294c0",
 "backend/kiwoom_us_value_collector.py":"3172a3c5e686ccb61f1cf9f741335388303f0594",
}
def blob_sha(data):
 return hashlib.sha1(b"blob "+str(len(data)).encode()+bytes([0])+data).hexdigest()
files=[]
for rel,expected in EXPECTED.items():
 p=APP/rel
 if p.is_symlink() or not p.is_file(): raise RuntimeError("deployed_file_missing:"+rel)
 data=p.read_bytes()
 bp=DATA/".top100-predeploy-20261130"/rel
 if bp.is_symlink() or not bp.is_file(): raise RuntimeError("backup_missing:"+rel)
 backup_data=bp.read_bytes()
 files.append({"path":rel,"deployed_sha":blob_sha(data),"matches_main":blob_sha(data)==expected,
               "backup_sha":blob_sha(backup_data),"backup_preserved":blob_sha(backup_data)==BACKUP[rel]})
def snapshot(name,expected_count):
 p=DATA/name
 if p.is_symlink() or not p.is_file():
  return {"file":name,"exists":False}
 data=json.loads(p.read_text(encoding="utf-8"))
 items=data.get("items",[])
 ranks=[x.get("rank") for x in items]
 symbols=[x.get("symbol") for x in items]
 return {"file":name,"exists":True,"count":len(items),
         "ranks_sequential":ranks==list(range(1,expected_count+1)),
         "symbols_unique":len(symbols)==len(set(symbols)),
         "count_expected":len(items)==expected_count}
print("TOP100_DEPLOY_VERIFY="+json.dumps({
 "files":files,
 "top20":snapshot("kiwoom-us-top20-news.json",20),
 "top100":snapshot("kiwoom-us-top100-news.json",100)
},ensure_ascii=True),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
