"""Read-only pre-change inspection of the TOP20 -> chart-bootstrap systemd hook."""
import hashlib, json, subprocess
from pathlib import Path

units = [
    "gaemigtp-kiwoom-us-value.service",
    "gaemigtp-kiwoom-us-value.timer",
    "gaemigtp-kiwoom-us-chart-bootstrap.service",
    "gaemigtp-kiwoom-us-chart-bootstrap.timer",
]
def run(args):
    p=subprocess.run(args, capture_output=True, text=True, timeout=10, check=False)
    return p.returncode, p.stdout.strip(), p.stderr.strip()
for unit in units:
    rc, out, err = run(["systemctl", "show", unit,
        "--property=Id,LoadState,ActiveState,SubState,UnitFileState,FragmentPath,TriggeredBy,Triggers,OnSuccess,Result"])
    print("STATE="+json.dumps({"unit":unit,"returncode":rc,"properties":out.splitlines()},ensure_ascii=False),flush=True)
    rc, cat, err = run(["systemctl","cat",unit])
    if rc == 0 and cat:
        path = None
        for line in cat.splitlines():
            if line.startswith("# "):
                candidate = line[2:].strip()
                if candidate.startswith("/") and Path(candidate).is_file():
                    path = Path(candidate)
                    break
        if path and not path.is_symlink():
            raw=path.read_bytes()
            print("UNIT_FILE="+json.dumps({"unit":unit,"path":str(path),
                "git_blob_sha":hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest(),
                "bytes":len(raw),"contents":raw.decode(errors="replace")},ensure_ascii=False),flush=True)
        else:
            print("UNIT_CAT="+json.dumps({"unit":unit,"contents":cat},ensure_ascii=False),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
