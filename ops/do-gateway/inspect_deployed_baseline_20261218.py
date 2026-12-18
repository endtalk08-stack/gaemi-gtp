"""Read-only: which baseline code is deployed, and the stored 12-17 after-hours trades.

No writes, no restarts. Only reads files and systemd properties.
"""
import hashlib, json, subprocess
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
SYMBOLS = ["QQQ", "SPY", "DIA", "SOXX", "XLK", "NVDA", "AAPL", "MSFT", "TSLA", "MU", "JPM"]


def emit(k, v):
    print(k + "=" + json.dumps(v, ensure_ascii=False), flush=True)


def git_blob_sha(path):
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


for rel in ("backend/us_quote_change.py", "backend/kiwoom_us_top20_api.py", "backend/kiwoom_us_live_prices.py"):
    p = APP / rel
    try:
        emit("DEPLOYED_SHA", {"file": rel, "sha": git_blob_sha(p), "mtime": p.stat().st_mtime})
    except Exception as e:
        emit("DEPLOYED_SHA_ERROR", {"file": rel, "error": type(e).__name__})
try:
    src = (APP / "backend/us_quote_change.py").read_text()
    start = src.index("def _verified_baseline")
    emit("DEPLOYED_VERIFIED_BASELINE", src[start:src.index("\n\n\n", start)])
except Exception as e:
    emit("DEPLOYED_VERIFIED_BASELINE_ERROR", type(e).__name__)
for unit in ("gaemigtp-kiwoom-us-top20-api.service", "gaemigtp-kiwoom-us-top20-https.service"):
    try:
        out = subprocess.run(["systemctl", "show", unit, "-p", "ActiveEnterTimestamp", "-p", "ActiveState"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        emit("UNIT", {"unit": unit, "show": out})
    except Exception as e:
        emit("UNIT_ERROR", {"unit": unit, "error": type(e).__name__})
try:
    data = json.loads(Path("/var/lib/gaemigtp-news/us-regular-last-verified.json").read_text())
    emit("CLOSE_FILE_DAY", data.get("day"))
    ah = data.get("after_hours") or {}
    emit("AFTER_HOURS_DAYS", sorted(ah))
    for day in ("2026-12-16", "2026-12-17"):
        emit("AFTER_HOURS_TRADES", {"day": day, "rows": {s: (ah.get(day) or {}).get(s) for s in SYMBOLS}})
    items = data.get("items") or {}
    emit("CLOSE_ITEMS", {s: items.get(s) for s in SYMBOLS})
except Exception as e:
    emit("CLOSE_FILE_ERROR", type(e).__name__)
