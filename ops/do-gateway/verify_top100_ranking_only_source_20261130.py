"""Read-only source comparison before TOP100 ranking-only registration."""
import ast
import hashlib
import json
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
FILES = {
    "backend/kiwoom_us_value_collector.py": "3172a3c5e686ccb61f1cf9f741335388303f0594",
    "backend/providers/kiwoom_us_rankings.py": "a0aba47de5940d86153d80e7c0abeb174cff6793",
}
for name, expected in FILES.items():
    path = APP / name
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("unexpected_source_path")
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    tree = ast.parse(raw, filename=name)
    print("SOURCE=" + json.dumps({
        "path": name, "blob": blob, "matches_historical": blob == expected,
        "bytes": len(raw),
        "functions": [node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))],
    }), flush=True)
for name in ("gaemigtp-kiwoom-us-value.service", "gaemigtp-kiwoom-us-value.timer"):
    path = Path("/etc/systemd/system") / name
    if not path.is_file() or path.is_symlink():
        continue
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    schedule = [line for line in raw.decode().splitlines()
                if line.startswith(("OnCalendar=", "OnUnitActiveSec=", "OnBootSec=", "AccuracySec=", "Persistent="))]
    print("UNIT=" + json.dumps({"name": name, "blob": blob, "schedule": schedule}), flush=True)
print("READ_ONLY_COMPLETE", flush=True)
