"""Report only file presence and scheduler state for retired stock-reason jobs."""
import json
from pathlib import Path
import subprocess

app = Path("/opt/gaemigtp-news/app")
files = ("backend/us_news_ai_daily.py", "backend/data/us/stock_move_analysis_prompt.json", "backend/us_move_news.py")
print("LEGACY_WHY_FILES=" + json.dumps({name: (app / name).is_file() for name in files}), flush=True)
props = ("LoadState", "ActiveState", "UnitFileState", "NextElapseUSecRealtime", "TimersCalendar")
for unit in ("gaemigtp-us-news-ai.timer", "gaemigtp-us-stock-analysis.timer", "gaemigtp-us-stock-analysis.service", "gaemigtp-us-move-news.timer"):
    rs = subprocess.run(["systemctl", "show", "--no-pager", "-p", ",".join(props), unit], text=True, capture_output=True, timeout=5)
    values = dict(row.split("=",1) for row in rs.stdout.splitlines() if "=" in row)
    print("LEGACY_WHY_UNIT=" + json.dumps({"unit": unit, **values}), flush=True)
