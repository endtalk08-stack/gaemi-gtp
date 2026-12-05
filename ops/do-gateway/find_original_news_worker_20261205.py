#!/usr/bin/env python3
"""Read-only: find the original stock news collection worker on the server. No secrets printed."""
import subprocess
from pathlib import Path

def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30).stdout

print("== UNIT ==")
print(sh("systemctl cat gaemigtp-news.service 2>&1 | grep -v -i 'key\\|secret\\|token\\|password' | head -40"))
print("== APP TOP ==")
print(sh("ls -la /opt/gaemigtp-news/ /opt/gaemigtp-news/app 2>&1 | head -50"))
print("== PY FILES WITH NAVER / STOCK NEWS (path size mtime) ==")
print(sh("grep -rIl -i 'naver' /opt/gaemigtp-news/app --include=*.py 2>/dev/null | xargs -r ls -la --time-style=long-iso | awk '{print $5, $6, $7, $8}' | head -40"))
print("== OTHER DIRS ==")
print(sh("ls -d /opt/* /srv/* /home/*/ 2>/dev/null | head -20"))
