"""Read-only check after PR #760 deploy: new code in place, ORCL result news made. No writes."""
import json
import subprocess
from pathlib import Path

u = "gaemigtp-us-econ-calendar.service"
src = Path("/opt/gaemigtp-news/app/backend/us_econ_calendar.py").read_text(encoding="utf-8")
print("CODE_HAS_MISSING_NEWS=%s" % ("def missing_earnings_news" in src), flush=True)
j = subprocess.run(["journalctl", "-u", u, "--since", "-10min", "--no-pager", "-o", "short-iso"],
                   capture_output=True, text=True)
lines = j.stdout.splitlines()
for l in [l for l in lines if "Traceback" in l or "Error" in l or "earnings_news" in l][-10:]:
    print("JOURNAL_KEY=" + l[:240], flush=True)
for l in lines[-4:]:
    print("JOURNAL=" + l[:240], flush=True)
state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
for item in state.get("earnings") or []:
    if item.get("ticker") == "ORCL":
        print("ORCL_SCHEDULE time=%s tbd=%s eps=%s" % (item.get("time"), item.get("time_tbd"), item.get("eps_actual")), flush=True)
for row in state.get("news") or []:
    if "ORCL" in (row.get("tickers") or []):
        print("ORCL_NEWS=%s | %s | issues=%s | published=%s" % (row.get("category"), row.get("title"),
              row.get("issues"), row.get("published_at")), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
