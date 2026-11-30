"""Read-only TOP100 preparation: no new tokens, subscriptions, DB writes or restart."""
import json
import os
from pathlib import Path
import re
import subprocess
from collections import Counter

APP = Path("/opt/gaemigtp-news/app")
DATA = Path("/var/lib/gaemigtp-news")
TOP20 = DATA / "kiwoom-us-top20-news.json"
def emit(kind, obj):
    print(kind + "=" + json.dumps(obj, ensure_ascii=False), flush=True)

def command(args):
    return subprocess.run(args, capture_output=True, text=True, timeout=10, check=False).stdout

def main():
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            mem[key] = int(value.strip().split()[0])
    emit("RESOURCES", {"memory_kib": mem, "load_1_5_15": os.getloadavg(),
                       "cpu_count": os.cpu_count()})
    names = set()
    for line in command(["systemctl", "list-unit-files", "--type=service,timer",
                         "--no-legend", "--no-pager"]).splitlines():
        unit = line.split()[0] if line.split() else ""
        if re.fullmatch(r"gaemigtp-[A-Za-z0-9_.@-]+\.(service|timer)", unit):
            names.add(unit)
    for unit in sorted(names):
        if re.search(r"kiwoom|rank|top20|move-news|news-ai", unit, re.I):
            status = command(["systemctl", "show", unit,
                              "--property=ActiveState,SubState,MainPID,MemoryCurrent,CPUUsageNSec,FragmentPath"])
            emit("UNIT", {"name": unit, "status": status.strip().splitlines()})
    for root in (APP / "backend", APP / "ops", APP / "deploy", Path("/etc/systemd/system"),
                 Path("/usr/local/bin"), Path("/usr/local/sbin")):
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            try:
                if (path.is_symlink() or not path.is_file()
                        or path.suffix not in (".py", ".sh", ".service", ".timer", "")
                        or path.stat().st_size > 512000):
                    continue
                raw = path.read_text(errors="replace")
                if ("kiwoom-us-top20-news.json" in raw or "usa20540" in raw):
                    emit("SOURCE_MATCH", {"path": str(path),
                         "snapshot_reference": "kiwoom-us-top20-news.json" in raw,
                         "ranking_tr": "usa20540" in raw,
                         "write_indicators": bool(re.search(r"write_text|json\.dump\(|os\.replace|\.rename\(", raw))})
            except OSError:
                continue
    for path in sorted(DATA.glob("*")):
        if (re.search(r"rank|top20|top100|trading.value", path.name, re.I)
                and path.is_file() and not path.is_symlink()):
            emit("RANK_FILE", {"name": path.name, "bytes": path.stat().st_size})
    if TOP20.is_file() and not TOP20.is_symlink():
        data = json.loads(TOP20.read_text())
        rows = data.get("items", [])
        emit("TOP20", {"captured_at": data.get("captured_at"),
                       "count": len(rows), "exchanges": dict(Counter(r.get("exchange") for r in rows)),
                       "symbols": [r.get("symbol") for r in rows]})
    print("READ_ONLY_COMPLETE", flush=True)

if __name__ == "__main__":
    main()
