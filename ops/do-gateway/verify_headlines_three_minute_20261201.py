"""Read-only verification of deployed headline timer, loaded interval, and service state."""
import hashlib,json,subprocess,os
from pathlib import Path
def sha(raw): return hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()
p=Path("/etc/systemd/system/gaemigtp-kr-headlines.timer")
b=Path("/var/lib/gaemigtp-news/.headlines-interval-predeploy-20261201/gaemigtp-kr-headlines.timer")
print("FILES="+json.dumps({"timer":sha(p.read_bytes()),"backup":sha(b.read_bytes()),"three_minute_file":"OnUnitActiveSec=3min" in p.read_text()}),flush=True)
assert sha(p.read_bytes())=="3732a2e2d690d9772ead8674bb972c96466e5d95"
assert sha(b.read_bytes())=="e6527c76e03f0008bc83858c87eef8d98f6f835e"
for unit in ("gaemigtp-kr-headlines.timer","gaemigtp-kr-headlines.service","gaemigtp-kiwoom-us-top20-https.service","gaemigtp-kiwoom-us-value.timer"):
    r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,Result,TimersMonotonic,NeedDaemonReload,ExecMainStartTimestamp,ExecMainExitTimestamp,LastTriggerUSec,NextElapseUSecMonotonic"],capture_output=True,text=True,timeout=10)
    print("UNIT="+json.dumps({"unit":unit,"state":r.stdout.splitlines()}),flush=True)
print("LOAD="+json.dumps({"load":os.getloadavg(),"cpu_count":os.cpu_count()}),flush=True)
