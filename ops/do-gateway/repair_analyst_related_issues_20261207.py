"""One-time, narrowly scoped repair of stored TradingView analyst related-issue chips."""
import json, os, re, sys, tempfile, datetime as dt
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.us_macro_news import upload_json

state_path = Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
state = json.loads(state_path.read_text(encoding="utf-8"))
rows = state.get("news")
if not isinstance(rows, list):
    raise RuntimeError("analyst_news_state_missing")

pattern = re.compile(
    r"목표주가를\s+([\d,.]+)달러에서\s+([\d,.]+)달러로\s+([\d.]+)%\s+(올렸다|내렸다)"
)
changed = []
for row in rows:
    if not isinstance(row, dict) or row.get("category") != "투자의견" or row.get("data_source") != "TradingView":
        continue
    match = pattern.search(str(row.get("title") or ""))
    if not match:
        continue
    action = "상향" if match.group(4) == "올렸다" else "하향"
    issue = "목표주가 %s%% %s" % (match.group(3).rstrip("0").rstrip("."), action)
    if row.get("issues") != [issue]:
        row["issues"] = [issue]
        changed.append({"ticker": (row.get("tickers") or ["?"])[0], "issue": issue})

if changed:
    fd, temp = tempfile.mkstemp(dir=str(state_path.parent), prefix=".analyst-issue-repair-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False)
        os.replace(temp, state_path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    upload_json({"ok": True, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "items": rows},
                "news/stocks/us/OWNNEWS.json")

print("ANALYST_ISSUES_REPAIRED=" + str(len(changed)), flush=True)
for row in changed[:20]:
    print("REPAIRED=" + json.dumps(row, ensure_ascii=False), flush=True)
print("NO_CHANGE" if not changed else "R2_AND_LOCAL_STATE_UPDATED", flush=True)
