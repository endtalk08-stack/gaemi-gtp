"""Read-only deployment readiness check, no news calls or writes."""
import pathlib, subprocess, json, os, re
app=pathlib.Path("/opt/gaemigtp-news/app")
gateway=pathlib.Path("/usr/local/sbin/gaemi-do-gateway")
try:
    source=gateway.read_text()
    block=source.split("\n  enable-timer)",1)[-1].split("\n    ;;",1)[0]
    allowed="gaemigtp-us-reuters-own-news.timer" in block
except PermissionError:
    allowed="unreadable"
def unit(name):
    r=subprocess.run(["systemctl","show",name,"--property=LoadState,ActiveState,UnitFileState,Result"],capture_output=True,text=True)
    return dict(line.split("=",1) for line in r.stdout.splitlines() if "=" in line)
print("REUTERS_READINESS="+json.dumps({
 "timer_allowed":allowed,
 "collector_installed":(app/"backend/us_reuters_own_news.py").is_file(),
 "reuters_timer":unit("gaemigtp-us-reuters-own-news.timer"),
 "reuters_service":unit("gaemigtp-us-reuters-own-news.service"),
 "existing_econ_timer":unit("gaemigtp-us-econ-calendar.timer"),
 "existing_macro_timer":unit("gaemigtp-us-macro-news.timer"),
 "groq_key_present":bool(os.environ.get("GROQ_API_KEY")),
 "production_write":"NONE"
}),flush=True)
