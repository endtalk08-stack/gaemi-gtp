"""Read-only backup metadata and operating quote state. No Kiwoom login."""
import os, json, hashlib, stat, subprocess, re
from pathlib import Path
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
root=Path("/var/backups/gaemi-gateway")
try:
    st=root.stat()
    emit("BACKUP_DIRECTORY",{"mode":oct(stat.S_IMODE(st.st_mode)),"list_access":os.access(root,os.R_OK|os.X_OK)})
    rows=[]
    for p in root.iterdir():
        if not p.name.startswith("kiwoom_probe.py.") or not p.name.endswith(".before") or p.is_symlink(): continue
        try:
            b=p.read_bytes()
            rows.append({"name":p.name,"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"original_match":len(b)==9018 and hashlib.sha256(b).hexdigest()=="9b02cae1bf4c5a0da72087303452d667d5e96772aa95264cf8a365efe5c80a25"})
        except OSError as e: rows.append({"name":p.name,"read_error":type(e).__name__})
    emit("PROBE_BACKUPS",rows)
except OSError as e: emit("BACKUP_ACCESS_ERROR",type(e).__name__)
unit="gaemigtp-kiwoom-us-top20-https.service"
try:
    r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,MainPID,ExecMainStartTimestamp"],capture_output=True,text=True,timeout=6)
    emit("SERVICE_STATE",r.stdout.strip().splitlines())
    r=subprocess.run(["journalctl","--no-pager","-u",unit,"--since","2026-12-07 18:40:00 UTC","-n","400"],capture_output=True,text=True,timeout=8)
    lines=[s for s in r.stdout.splitlines() if re.search(r"KIWOOM_(BRKB|QQQ_FE_(CONNECTED|RECONNECT)|INDUSTRY_STOCK_FE_REGISTERED|FE_RX_COUNTS)",s)]
    emit("OPERATING_LOG",{"returncode":r.returncode,"rows":lines[-30:],"permission_warning":bool(re.search("permission|not seeing messages|access denied",r.stderr,re.I))})
except Exception as e: emit("SERVICE_READ_ERROR",type(e).__name__)
