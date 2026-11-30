"""Read-only inspect deployment gateway implementation for systemd unit handling."""
import json, re
from pathlib import Path

path=Path("/usr/local/sbin/gaemi-do-gateway")
if not path.is_file() or path.is_symlink():
    raise RuntimeError("gateway_script_unavailable")
lines=path.read_text(errors="replace").splitlines()
matches=[]
for i,line in enumerate(lines):
    if re.search(r"deploy|daemon-reload|systemctl|backup|restart|case \$|case \"\$|operation",line,re.I):
        lo=max(0,i-2); hi=min(len(lines),i+5)
        matches.append({"line":i+1,"context":lines[lo:hi]})
print("GATEWAY_CAPABILITIES="+json.dumps(matches[:80],ensure_ascii=False),flush=True)
for name in ("gaemigtp-kiwoom-us-value.service.d","gaemigtp-kiwoom-us-chart-bootstrap.service.d"):
    p=Path("/etc/systemd/system")/name
    print("DROPIN_DIR="+json.dumps({"name":name,"exists":p.is_dir(),
        "files":sorted(x.name for x in p.iterdir() if x.is_file() and not x.is_symlink()) if p.is_dir() else []}),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
