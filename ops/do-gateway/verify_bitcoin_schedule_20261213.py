"""Read-only diagnostic for Bitcoin scheduled news integration."""
import os, subprocess, pathlib, json, sys
root=pathlib.Path("/opt/gaemigtp-news/app")
for name in ("backend/us_econ_calendar.py","backend/us_bitcoin_own_news.py"):
    p=root/name
    print("DEPLOYED="+json.dumps({"path":name,"exists":p.exists(),"sha":subprocess.check_output(["git","hash-object",str(p)],text=True).strip() if p.exists() else None,"hook":("run_bitcoin_news" in p.read_text()) if p.exists() else False}),flush=True)
result=subprocess.run(["systemctl","show","gaemigtp-us-econ-calendar.service","--property=FragmentPath,DropInPaths,EnvironmentFiles,WorkingDirectory,ExecStart"],capture_output=True,text=True)
# Only fixed unit paths/command; no environment variable values.
for line in result.stdout.splitlines():
    if line.startswith(("FragmentPath=","DropInPaths=","EnvironmentFiles=","WorkingDirectory=","ExecStart=")):
        print("UNIT="+line,flush=True)
p=pathlib.Path("/var/lib/gaemigtp-news/us-bitcoin-own-news-state.json")
if p.exists():
    d=json.loads(p.read_text()); print("STATE="+json.dumps({"last_checked":d.get("last_checked"),"count":len(d.get("items",[])),"attempts":len(d.get("attempts",{})),"dirty":d.get("dirty")}),flush=True)
else: print("STATE=missing",flush=True)
print("GATEWAY_GROQ_KEY_PRESENT="+str(bool(os.environ.get("GROQ_API_KEY"))),flush=True)
