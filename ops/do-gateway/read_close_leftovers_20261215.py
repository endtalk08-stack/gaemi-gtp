#!/usr/bin/env python3
"""Read-only: what the server-only us_market_close files are, and whether the live market AI uses them."""
import subprocess, datetime as dt
from pathlib import Path
APP = Path("/opt/gaemigtp-news/app")
def sh(cmd):
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()
for p in sorted(list(APP.rglob("*market_close*"))):
    if "venv" in p.parts or ".git" in p.parts: continue
    st = p.stat()
    print("S| FILE %s %s %d" % (p.relative_to(APP), dt.datetime.utcfromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%MZ"), st.st_size))
print("S| GIT_TRACKED:\n" + sh(f"cd {APP} && git ls-files 2>/dev/null | grep -i market_close || echo none"))
print("S| REFS_IN_OTHER_PY:\n" + sh(f"grep -rln 'us_market_close\\|market_close_job' {APP} --include=*.py --exclude-dir=venv --exclude-dir=.git | grep -v 'market_close' || echo none"))
print("S| REFS_LINES:\n" + sh(f"grep -rn 'us_market_close\\|market_close_job' {APP} --include=*.py --exclude-dir=venv --exclude-dir=.git | grep -v '/[^/]*market_close[^/]*:' | head -20"))
print("S| SYSTEMD:\n" + sh("grep -rln 'market_close' /etc/systemd/system 2>/dev/null || echo none"))
print("S| CRON:\n" + sh("(crontab -l 2>/dev/null; cat /etc/crontab /etc/cron.d/* 2>/dev/null) | grep -i market_close || echo none"))
print("S| PROCS:\n" + sh("ps aux | grep -i market_close | grep -v grep || echo none"))
print("S| GATEWAY:\n" + sh("grep -n 'market_close' /usr/local/sbin/gaemi-do-gateway || echo none"))
print("S| MARKET_AI_UNIT:\n" + sh("systemctl show gaemigtp-us-market-ai.service -p ExecStart -p ActiveState -p Result --no-pager; systemctl list-timers gaemigtp-us-market-ai.timer --no-pager | head -3"))
print("S| MARKET_AI_MODEL:\n" + sh(f"grep -n '^MODEL' {APP}/backend/us_market_ai.py"))
print("S| MARKET_AI_LAST_LOG:\n" + sh("journalctl -u gaemigtp-us-market-ai.service --since '-2 days' --no-pager | tail -6"))
print("S| IMPORT_TRACE:\n" + sh(f"cd {APP} && /opt/gaemigtp-news/venv/bin/python -X importtime -c 'import backend.us_market_ai' 2>&1 | grep -i market_close || echo none"))
