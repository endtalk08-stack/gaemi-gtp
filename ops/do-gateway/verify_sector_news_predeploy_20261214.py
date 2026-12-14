"""Read-only check for PR #753 before deploying us_econ_calendar.py. No uploads, no state writes."""
import json, pathlib, subprocess, sys, re
APP = "/opt/gaemigtp-news/app"
for name in ("backend/us_econ_calendar.py", "backend/us_sector_news.py"):
    p = pathlib.Path(APP) / name
    sha = subprocess.check_output(["git", "hash-object", str(p)], text=True).strip() if p.exists() else None
    print("DEPLOYED=" + json.dumps({"path": name, "sha": sha}), flush=True)
# Does the server's R2 uploader restrict object keys? Print only key-related lines.
for cand in ("backend/services/r2_news_uploader.py", "backend/r2_news_uploader.py"):
    p = pathlib.Path(APP) / cand
    if p.exists():
        for i, line in enumerate(p.read_text().splitlines(), 1):
            if re.search(r"news/stocks|ALLOW|allowed|object_key|startswith|fullmatch", line):
                print("UPLOADER=%s:%d %s" % (cand, i, line.strip()[:200]), flush=True)
sys.path.insert(0, APP)
import backend.us_sector_news as job
try:
    data = job.fetch_map()
    print("ETF_QUOTES=" + json.dumps([[q.get("symbol"), q.get("change_pct"), q.get("market_session"), q.get("stale")]
                                      for q in data.get("etf_quotes") or []], ensure_ascii=False), flush=True)
    rows = job.read_rows(data)
    print("ROWS=%d" % len(rows), flush=True)
    for row in rows:
        print("ROW=" + json.dumps({k: row[k] for k in ("name", "etf", "change_pct", "rank")} |
                                  {"stocks": len(row["stocks"])}, ensure_ascii=False), flush=True)
    sectors, lines, issues = job.build(rows, [])
    print("SAMPLE_ISSUES=" + json.dumps(issues, ensure_ascii=False), flush=True)
    print("SAMPLE_BODY=" + " ".join(lines), flush=True)
except Exception as exc:
    print("FETCH_FAILED=" + type(exc).__name__ + " " + str(exc)[:200], flush=True)
r = subprocess.run(["systemctl", "show", "gaemigtp-us-econ-calendar.service", "--property=Result,ExecMainStatus,User"], capture_output=True, text=True)
print("UNIT=" + r.stdout.replace("\n", " "), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
