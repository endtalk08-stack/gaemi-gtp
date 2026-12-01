"""Read-only pre-deployment inspection for analyst-news backend."""
import ast
import hashlib
import pathlib
import subprocess

target = pathlib.Path("/opt/gaemigtp-news/app/backend/us_analyst_news.py")
if not target.is_file() or target.is_symlink():
    raise SystemExit("ABORT: target missing or not a regular file")
data = target.read_bytes()
ast.parse(data.decode("utf-8"), filename=str(target))
print("SERVER_FILE_EXISTS=1")
print("SERVER_FILE_SHA256=" + hashlib.sha256(data).hexdigest())
print("SERVER_FILE_BYTES=" + str(len(data)))
print("SERVER_FILE_SYNTAX=PASS")
for unit in ("gaemigtp-us-econ-calendar.timer", "gaemigtp-us-econ-calendar.service", "gaemigtp-news.service"):
    p = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
    print("UNIT_" + unit.replace(".", "_").replace("-", "_").upper() + "=" + (p.stdout.strip() or p.stderr.strip() or "unknown"))
