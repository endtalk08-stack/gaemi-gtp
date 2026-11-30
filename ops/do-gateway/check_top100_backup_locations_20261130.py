"""Read-only check of safe locations for a temporary pre-deploy backup."""
import json, os, stat
from pathlib import Path

paths = [
    Path("/opt/gaemigtp-news/app"),
    Path("/var/lib/gaemigtp-news"),
    Path("/var/backups"),
    Path("/tmp"),
    Path.home(),
]
result = {
    "uid": os.getuid(), "euid": os.geteuid(),
    "groups": os.getgroups(),
    "locations": [],
}
for p in paths:
    try:
        st = p.stat()
        result["locations"].append({
            "path": str(p), "exists": True, "is_symlink": p.is_symlink(),
            "mode": oct(stat.S_IMODE(st.st_mode)),
            "readable": os.access(p, os.R_OK),
            "writable": os.access(p, os.W_OK),
            "searchable": os.access(p, os.X_OK),
        })
    except OSError as exc:
        result["locations"].append({"path": str(p), "error": type(exc).__name__})
for rel in ("backend/providers/kiwoom_us_rankings.py", "backend/kiwoom_us_value_collector.py"):
    p = Path("/opt/gaemigtp-news/app") / rel
    result.setdefault("source_files", []).append({
        "path": rel, "exists": p.is_file() and not p.is_symlink(),
        "readable": p.is_file() and os.access(p, os.R_OK),
    })
print("TOP100_BACKUP_LOCATION_CHECK=" + json.dumps(result, ensure_ascii=True), flush=True)
print("READ_ONLY_COMPLETE", flush=True)
