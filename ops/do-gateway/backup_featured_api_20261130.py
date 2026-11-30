"""Backup only the existing quote API file before approved deployment."""
import hashlib,json,os,subprocess
from pathlib import Path
app=Path("/opt/gaemigtp-news/app")
data=Path("/var/lib/gaemigtp-news")
expected={"backend/kiwoom_us_top20_api.py":"2086fd7b040164b1d63b086573e789feae9c029a","backend/kiwoom_us_live_prices.py":"b3c1d3f661ead04336edd0d378b0ba35c5cbb5b4","backend/providers/kiwoom_us_industries.py":"bebcba7f7d97de42f5b652c2b7cea559de9c7ac2"}
def sha(raw): return hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()
for rel,digest in expected.items():
    p=app/rel
    if p.is_symlink() or not p.is_file() or sha(p.read_bytes())!=digest:
        raise RuntimeError("server_source_changed:"+rel)
    print("SOURCE_MATCH="+rel,flush=True)
for unit in ("gaemigtp-kiwoom-us-top20-https.service","gaemigtp-kiwoom-us-top20-api.service","gaemigtp-kiwoom-us-value.timer"):
    r=subprocess.run(["systemctl","is-active",unit],capture_output=True,text=True,timeout=10)
    if r.stdout.strip()!="active": raise RuntimeError("unit_not_active:"+unit)
    print("ACTIVE="+unit,flush=True)
root=data/".featured-industry-predeploy-20261130"
if root.is_symlink(): raise RuntimeError("unsafe_backup")
root.mkdir(mode=0o700,exist_ok=True)
dest=root/"kiwoom_us_top20_api.py"
raw=(app/"backend/kiwoom_us_top20_api.py").read_bytes()
if not dest.exists():
    with os.fdopen(os.open(str(dest),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
if dest.is_symlink() or dest.read_bytes()!=raw: raise RuntimeError("backup_mismatch")
print("BACKUP_VERIFIED="+str(dest)+" SHA="+sha(raw),flush=True)
