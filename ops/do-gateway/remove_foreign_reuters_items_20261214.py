"""Approved by 민재 (2026-12-14 08:13 "해외 5건만 지워"): back up the Reuters own-news state, then remove exactly
5 foreign items (India x2, Japan x2, South Africa x1) and re-upload REUTERSOWN.json. Gold item stays. No collection or AI."""
import fcntl,json,pathlib,shutil,os,sys,time,urllib.request,datetime as dt
APP="/opt/gaemigtp-news/app";sys.path.insert(0,APP)
# Load R2 credentials the same way the systemd unit does (first run failed: r2_upload_failed, state left unchanged).
for line in pathlib.Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line=line.strip()
    if line and not line.startswith("#") and "=" in line:
        k,v=line.removeprefix("export ").split("=",1);os.environ.setdefault(k.strip(),v.strip().strip("'\""))
from backend.us_bitcoin_own_news import read_state,write_state
from backend.us_reuters_own_news import STATE_PATH,upload
REMOVE={"17c23bc90491548a","3479aa5551e71a19","3bc6c716c43b1cce","56ac3d3e34e883cb","98dbe61042491812"}
BACKUP_DIR=pathlib.Path("/var/lib/gaemigtp-news/.reuters-own-news-backup-20261214")
if BACKUP_DIR.is_symlink():raise SystemExit("backup dir is symlink")
BACKUP_DIR.mkdir(mode=0o700,exist_ok=True)
with open(str(STATE_PATH)+".lock","a") as lock:
    for _ in range(60):
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
        except BlockingIOError:time.sleep(2)
    else:raise SystemExit("lock busy")
    backup=BACKUP_DIR/("us-reuters-own-news-state-"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+".json")
    shutil.copy2(STATE_PATH,backup);os.chmod(backup,0o600)
    print("BACKUP="+str(backup)+" bytes="+str(backup.stat().st_size),flush=True)
    state=read_state(STATE_PATH)
    before=[i.get("id") for i in state["items"]]
    state["items"]=[i for i in state["items"] if i.get("id") not in REMOVE]
    removed=sorted(set(before)-{i.get("id") for i in state["items"]})
    print("REMOVED="+json.dumps(removed)+" BEFORE="+str(len(before))+" AFTER="+str(len(state["items"])),flush=True)
    if set(removed)!=REMOVE:print("WARN_NOT_ALL_FOUND",flush=True)
    upload({"ok":True,"generated_at":dt.datetime.now(dt.timezone.utc).isoformat(),"items":state["items"]})
    state["dirty"]=False;write_state(state,STATE_PATH)
    print("UPLOADED_KEEP="+json.dumps([[i.get("id"),i.get("keyword")] for i in state["items"]],ensure_ascii=False),flush=True)
time.sleep(30)
try:
    req=urllib.request.Request("https://gaemigtp-main.pages.dev/news/macro/us",headers={"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=20) as r:body=r.read().decode("utf-8","replace")
    print("SITE_FOREIGN_LEFT="+json.dumps([x for x in REMOVE if x in body])+" SITE_GOLD_PRESENT="+str("9820b24f278ee595" in body),flush=True)
except Exception as e:print("SITE_CHECK_ERROR="+type(e).__name__+" "+str(e)[:200],flush=True)
