#!/usr/bin/env python3
"""Read-only: where gpt-oss-120b is used on the server, related timer state, R2 freshness."""
import json, os, subprocess, sys
from pathlib import Path
APP = Path("/opt/gaemigtp-news/app")
def sh(cmd):
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()
print("S| GREP120=" + json.dumps(sh(f"grep -rln 'gpt-oss-120b' {APP}/backend {APP}/ops 2>/dev/null | grep -v '/ops/do-gateway/'").splitlines()))
units = ["gaemigtp-us-news-ai.timer","gaemigtp-us-news-ai.service","gaemigtp-us-stock-analysis.timer","gaemigtp-us-stock-analysis.service","gaemigtp-us-news-ai-trial.service","gaemigtp-us-market-news.timer","gaemigtp-us-market-ai.timer","gaemigtp-us-move-news.timer"]
for u in units:
    print("S| UNIT %s enabled=%s active=%s %s" % (u, sh(f"systemctl is-enabled {u}"), sh(f"systemctl is-active {u}"),
        sh(f"systemctl show {u} -p ExecMainStartTimestamp -p ExecMainExitTimestamp -p Result -p LastTriggerUSec -p NextElapseUSecRealtime --value | tr '\\n' '|'")))
print("S| TIMERS=" + json.dumps(sh("systemctl list-timers --all --no-pager | grep -E 'news-ai|stock-analysis|market-ai|market-news|move-news'").splitlines(), ensure_ascii=False))
print("S| CRON=" + json.dumps(sh("crontab -l 2>&1; ls /etc/cron.d 2>&1"), ensure_ascii=False))
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, str(APP))
from backend import us_news_ai_daily as job
for key in ["news/ai/us/TOP20.json","news/ai/us/PROFILES.json","news/ai/us/MARKET.json","news/ai/us/NVDA.json","news/stocks/us/NVDA.json","news/stocks/us/MKT-NASDAQ.json"]:
    try:
        d = job.read_r2_json(key)
    except Exception as e:
        print("S| R2 %s error=%s" % (key, type(e).__name__)); continue
    if not isinstance(d, dict):
        print("S| R2 %s none" % key); continue
    items = d.get("items")
    print("S| R2 %s generated_at=%s updated_at=%s model=%s day=%s items=%s keys=%s" % (key, d.get("generated_at"), d.get("updated_at"), d.get("model"), d.get("exchange_day"), len(items) if isinstance(items, list) else None, sorted(d.keys())[:12]))
st = Path("/var/lib/gaemigtp-news/us-news-ai-state.json")
print("S| STATE exists=%s size=%s mtime=%s" % (st.exists(), st.stat().st_size if st.exists() else 0, sh(f"date -r {st} -Is") if st.exists() else ""))
