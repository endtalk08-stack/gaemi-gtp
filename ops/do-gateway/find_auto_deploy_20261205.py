#!/usr/bin/env python3
"""Read-only: how main-branch merges reach the server. No secrets printed."""
import subprocess

def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30).stdout

print("== APP GIT ==")
print(sh("git -C /opt/gaemigtp-news/app log -3 --format='%h %ad %s' --date=iso 2>&1 | cut -c1-140; git -C /opt/gaemigtp-news/app remote -v 2>&1 | sed 's#//[^@/]*@#//***@#' | head -2"))
print("== MARKET UNIT FILES: app copy vs installed ==")
print(sh("ls -la --time-style=long-iso /opt/gaemigtp-news/app/ops/systemd/ 2>&1 | grep -i 'market' ; echo ---; ls -la --time-style=long-iso /etc/systemd/system/ | grep -i 'gaemigtp-us-'"))
print("== ALL TIMERS ==")
print(sh("systemctl list-timers --all --no-pager 2>&1 | cut -c1-170 | head -30"))
print("== CRON / DEPLOY-LIKE UNITS ==")
print(sh("ls /etc/cron.d /etc/cron.hourly 2>&1 | head; crontab -l 2>&1 | head -5; systemctl list-unit-files --no-pager 2>&1 | grep -i -E 'deploy|sync|pull|webhook|update' | head"))
print("== WEBHOOK / LISTENERS ==")
print(sh("ss -ltnp 2>/dev/null | awk '{print $4, $6}' | head -15"))
