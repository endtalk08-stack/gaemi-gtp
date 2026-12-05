#!/usr/bin/env python3
"""Read-only: the installed collection timers and when they fire next."""
import subprocess

def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30).stdout

print("NOW_UTC=" + sh("date -u +%FT%TZ").strip() + " NOW_KST=" + sh("TZ=Asia/Seoul date +%FT%T").strip())
for unit in ("gaemigtp-us-news-ai.timer", "gaemigtp-us-market-news.timer", "gaemigtp-us-market-ai.timer"):
    print("== " + unit + " (installed file) ==")
    print(sh("grep -E 'Description|OnCalendar' /etc/systemd/system/%s; ls -la --time-style=long-iso /etc/systemd/system/%s | awk '{print $6,$7}'" % (unit, unit)))
    print("enabled=" + sh("systemctl is-enabled %s 2>&1" % unit).strip() + " active=" + sh("systemctl is-active %s 2>&1" % unit).strip())
print("== NEXT RUNS ==")
print(sh("systemctl list-timers --no-pager 'gaemigtp-us-news-ai.timer' 'gaemigtp-us-market-news.timer' 'gaemigtp-us-market-ai.timer' 2>&1 | cut -c1-170"))
print("== LAST STOCK COLLECTION RUNS ==")
print(sh("journalctl -u gaemigtp-us-news-ai.service --no-pager -o short-iso 2>&1 | grep -E 'Starting|us-news-collect\\] done' | tail -6 | cut -c1-170"))
