"""Read-only: why no 실적 news? Earnings lines from the calendar job journal (7 days) + state."""
import json, subprocess
from pathlib import Path
out = subprocess.run(["journalctl", "-u", "gaemigtp-us-econ-calendar.service", "--since", "7 days ago", "--no-pager", "-o", "short-iso"],
                     capture_output=True, text=True).stdout.splitlines()
print("JOURNAL_LINES", len(out))
keep = [l for l in out if "earnings" in l or "status=" in l]
import collections
c = collections.Counter()
for l in keep:
    for key in ("earnings_news=", "earnings_full=", "earnings_poll=", "earnings_error=", "earnings_skip="):
        if key in l:
            c[key + l.split(key, 1)[1].split()[0]] += 1
for k, v in sorted(c.items()):
    print("COUNT", k, v)
for l in [l for l in keep if "earnings_news=" in l or "earnings_error" in l][-15:]:
    print("LINE", l[:200])
for l in [l for l in keep if "earnings_poll=" in l][-5:]:
    print("POLL", l[:200])
for p in Path("/var/lib/gaemigtp-news").glob("*calendar*state*.json"):
    try:
        d = json.loads(p.read_text())
        print("STATE", p.name, list(d.keys())[:20])
        for k in d:
            if "earn" in k:
                v = d[k]
                print("  ", k, (json.dumps(v, ensure_ascii=False)[:600]))
    except Exception as exc:
        print("STATE_ERR", p.name, type(exc).__name__)
