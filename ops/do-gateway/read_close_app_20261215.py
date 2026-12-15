#!/usr/bin/env python3
"""Read-only: whether the server's old app.py (which imports the close files) is running."""
import subprocess
def sh(cmd):
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()
print("S| APP_PY_MTIME:\n" + sh("stat -c '%y %s' /opt/gaemigtp-news/app/app.py"))
print("S| APP_ROUTES:\n" + sh("grep -n 'route\\|@app\\.' /opt/gaemigtp-news/app/app.py | sed -n 1,40p"))
print("S| APP_120_140:\n" + sh("sed -n 118,140p /opt/gaemigtp-news/app/app.py"))
print("S| PROCS:\n" + sh("ps -eo pid,lstart,args | grep -E 'app\\.py|gunicorn|flask|waitress|uvicorn|app:app' | grep -v grep || echo none"))
print("S| UNITS_APP:\n" + sh("grep -rlE 'app\\.py|gunicorn|app:app' /etc/systemd/system 2>/dev/null || echo none"))
print("S| LISTEN:\n" + sh("ss -ltnp 2>/dev/null | head -20"))
