"""Check existing headline timer and server capacity, back up timer only."""
import hashlib,json,os,subprocess
from pathlib import Path
def sha(data): return hashlib.sha1(b"blob "+str(len(data)).encode()+bytes([0])+data).hexdigest()
p=Path("/etc/systemd/system/gaemigtp-kr-headlines.timer")
raw=p.read_bytes()
assert sha(raw)=="e6527c76e03f0008bc83858c87eef8d98f6f835e","timer_differs_from_main"
root=Path("/var/lib/gaemigtp-news/.headlines-interval-predeploy-20261201")
assert not root.is_symlink()
root.mkdir(mode=0o700,exist_ok=True)
dest=root/p.name
if not dest.exists():
    with os.fdopen(os.open(str(dest),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
assert not dest.is_symlink() and dest.read_bytes()==raw
print("BACKUP_VERIFIED="+str(dest)+" SHA="+sha(raw),flush=True)
for unit in ("gaemigtp-kr-headlines.timer","gaemigtp-kr-headlines.service","gaemigtp-kiwoom-us-top20-https.service","gaemigtp-kiwoom-us-value.timer"):
    r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,Result,TimersMonotonic,ExecMainStartTimestamp,ExecMainExitTimestamp,LastTriggerUSec,NextElapseUSecRealtime"],capture_output=True,text=True,timeout=8)
    print("UNIT="+json.dumps({"unit":unit,"state":r.stdout.splitlines()}),flush=True)
mem={line.split(":")[0]:int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith(("MemTotal:","MemAvailable:","SwapTotal:","SwapFree:"))}
print("CAPACITY="+json.dumps({"memory_kib":mem,"load_average":os.getloadavg(),"cpu_count":os.cpu_count()}),flush=True)
print("BASELINE_OK",flush=True)
