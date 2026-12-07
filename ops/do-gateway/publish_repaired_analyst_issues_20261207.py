"""Publish the already-repaired local analyst news state to R2 using the worker's env files."""
import json, os, sys
from pathlib import Path

for env_path in (Path("/etc/gaemigtp/news-worker.env"), Path("/var/lib/gaemigtp-news/r2.env")):
    if env_path.is_symlink() or not env_path.is_file():
        continue
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key.startswith("R2_") and value:
            os.environ[key] = value

required = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
missing = [key for key in required if not os.environ.get(key)]
if missing:
    raise RuntimeError("r2_environment_missing:" + ",".join(missing))

state_path = Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
state = json.loads(state_path.read_text(encoding="utf-8"))
rows = state.get("news")
if not isinstance(rows, list):
    raise RuntimeError("analyst_news_state_missing")
micron = [row for row in rows if isinstance(row, dict) and row.get("category") == "투자의견"
          and "MU" in (row.get("tickers") or [])]
if any(row.get("issues") != ["목표주가 41.5% 하향"] for row in micron
       if "목표주가를 1,300달러에서 760달러로" in str(row.get("title") or "")):
    raise RuntimeError("micron_issue_repair_not_present")

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.us_macro_news import upload_json
from datetime import datetime, timezone
upload_json({"ok": True, "generated_at": datetime.now(timezone.utc).isoformat(), "items": rows},
            "news/stocks/us/OWNNEWS.json")
print("R2_OWNNEWS_PUBLISHED=1", flush=True)
for row in micron:
    print("MICRON_ISSUE=" + json.dumps(row.get("issues"), ensure_ascii=False), flush=True)
print("R2_REPAIR_PUBLISH_COMPLETE", flush=True)
