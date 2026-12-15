#!/usr/bin/env python3
"""Read-only: is the server-only backend/services/us_market_close.py used by anything?"""
import json, subprocess
def sh(c):
    r = subprocess.run(["bash","-c",c],capture_output=True,text=True); return (r.stdout+r.stderr).strip()
A="/opt/gaemigtp-news/app"
print("S| FILES="+json.dumps(sh(f"ls -la {A}/backend/services/us_market_close* ").splitlines()))
print("S| HEAD="+json.dumps(sh(f"head -15 {A}/backend/services/us_market_close.py").splitlines(), ensure_ascii=False))
print("S| REFS_APP="+json.dumps(sh(f"grep -rln 'us_market_close' {A} --include=*.py 2>/dev/null | grep -v '/ops/do-gateway/'").splitlines()))
print("S| REFS_SYSTEMD="+json.dumps(sh("grep -rln 'us_market_close\\|market_close' /etc/systemd/system /lib/systemd/system 2>/dev/null").splitlines()))
print("S| UNITS_ALL="+json.dumps(sh("systemctl list-units --all --no-pager --plain 'gaemi*' | awk '{print $1,$3,$4}'").splitlines()))
print("S| PROC="+json.dumps(sh("ps -eo etime,cmd | grep -i market_close | grep -v grep").splitlines()))
print("S| WORKER="+json.dumps(sh(f"grep -rn 'market_close\\|120b' {A}/*.py {A}/worker* 2>/dev/null | head").splitlines(), ensure_ascii=False))
