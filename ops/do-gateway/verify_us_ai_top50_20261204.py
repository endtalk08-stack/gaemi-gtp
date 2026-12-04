"""Check the AI TOP50 rollout: unit time limit, today's 50 targets, and one
no-publish test analysis of a rank 21-50 stock (about 3,500 tokens)."""
import json, os, subprocess, sys
APP = "/opt/gaemigtp-news/app"
sys.path.insert(0, APP)
def show(unit, props):
    return subprocess.run(["systemctl", "show", unit, "-p", props], capture_output=True, text=True).stdout.strip().replace("\n", " ")
print("SERVICE", show("gaemigtp-us-news-ai.service", "ActiveState,TimeoutStartUSec"))
print("TIMER", show("gaemigtp-us-news-ai.timer", "ActiveState,NextElapseUSecRealtime"))
env = dict(os.environ)
for f in ("/etc/gaemigtp/news-worker.env", "/var/lib/gaemigtp-news/r2.env"):
    try:
        for line in open(f, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); env[k.strip()] = v.strip().strip('"')
    except OSError as exc:
        print("ENV_UNREADABLE", f, type(exc).__name__)
os.environ.update(env)
from backend import us_news_ai_daily as job
rows = job.read_top20()
print("TARGETS", len(rows))
print("RANKS", " ".join(f"{r['rank']}:{r['symbol']}" for r in rows))
pick = next((r for r in rows if r["rank"] > 20 and r["symbol"] in ("INTC", "SNDK", "PLTR", "CRM")), None) \
    or next((r for r in rows if r["rank"] > 20), None)
if pick:
    out = subprocess.run([sys.executable if os.path.exists("/opt/gaemigtp-news/venv/bin/python") is False
                          else "/opt/gaemigtp-news/venv/bin/python", "-m", "backend.us_news_ai_daily",
                          "--test-symbol", pick["symbol"]], cwd=APP, env=env, capture_output=True, text=True, timeout=240)
    print("TEST", pick["rank"], pick["symbol"], "exit", out.returncode)
    try:
        d = json.loads(out.stdout)
        print(json.dumps({k: d.get(k) for k in ("status", "stories", "tokens", "published")}, ensure_ascii=False)[:1500])
        print("SOURCES", len(d.get("sources") or []))
    except ValueError:
        print(out.stdout[-800:], out.stderr[-800:])
