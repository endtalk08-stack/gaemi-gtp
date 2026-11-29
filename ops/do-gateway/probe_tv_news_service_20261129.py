"""Read-only: what gaemigtp-tradingview-news.service runs, which hosts its code calls, whether a TradingView API key is referenced, and its recent log lines."""
import re, subprocess, pathlib
def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()
print("UNIT\n" + sh("systemctl cat gaemigtp-tradingview-news.service 2>&1 | grep -vE '^\\s*#' | grep -iE 'ExecStart|EnvironmentFile|WorkingDirectory|Restart|Description'"), flush=True)
print("STATE " + sh("systemctl show gaemigtp-tradingview-news.service -p ActiveState -p SubState -p ActiveEnterTimestamp"), flush=True)
exec_line = sh("systemctl show gaemigtp-tradingview-news.service -p ExecStart")
print("EXEC " + exec_line[:400], flush=True)
for m in set(re.findall(r"(/opt/[\w/.-]+\.py|backend\.[\w.]+)", exec_line)):
    path = pathlib.Path(m) if m.startswith("/") else pathlib.Path("/opt/gaemigtp-news/app") / (m.replace(".", "/") + ".py")
    if path.exists():
        text = path.read_text(errors="replace")
        print("CODE %s hosts=%s key_refs=%s" % (path, sorted(set(re.findall(r"https?://([\w.-]+)", text)))[:12],
              sorted(set(re.findall(r"[A-Z_]*(?:TRADINGVIEW|TVAPI|RAPIDAPI)[A-Z_]*", text)))), flush=True)
print("APP_GREP " + sh("grep -rlE 'tradingviewapi|RAPIDAPI|TRADINGVIEW_API' /opt/gaemigtp-news/app --include=*.py 2>/dev/null | head"), flush=True)
print("LOG\n" + sh("journalctl -u gaemigtp-tradingview-news.service -n 15 --no-pager 2>&1 | cut -c1-220"), flush=True)
