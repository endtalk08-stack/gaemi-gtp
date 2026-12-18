#!/usr/bin/env python3
"""Read-only, second pass: which services load the Groq key (equality only, values never
printed), what two leftover server files call, and qwen's live daily request limit.
Makes exactly ONE tiny qwen request (max 1 output token) to read rate-limit headers."""
import glob, hashlib, json, os, re, subprocess, urllib.request, urllib.error
ASSIGN = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
def emit(k, v): print(k + "=" + json.dumps(v, ensure_ascii=False, default=str), flush=True)
def read_key(path):
    try:
        with open(path, encoding="utf-8") as h:
            for line in h:
                m = ASSIGN.match(line.rstrip("\r\n"))
                if m and m.group(1) == "GROQ_API_KEY":
                    v = m.group(2).strip()
                    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"": v = v[1:-1]
                    return ("key", v.strip())
        return ("no_groq_key", None)
    except FileNotFoundError: return ("missing", None)
    except (OSError, UnicodeError) as e: return ("unreadable_" + type(e).__name__, None)
env_key = os.environ.get("GROQ_API_KEY", "").strip()
groups = {}
def label(v):
    d = hashlib.sha256(v.encode()).digest()
    groups.setdefault(d, "KEY_" + "ABCDEFGH"[len(groups)]); return groups[d]
emit("RUN_ENV_HAS_GROQ_KEY", bool(env_key))
if env_key: emit("RUN_ENV_KEY_GROUP", label(env_key))
files = ["/etc/gaemigtp/news-worker.env", "/etc/gaemigtp/kiwoom.env", "/var/lib/gaemigtp-news/r2.env",
         "/var/lib/gaemigtp-news/translate.env", "/var/lib/gaemigtp-news/tradingview.env", "/var/lib/gaemigtp-news/kis.env"]
files += [f for f in glob.glob("/etc/gaemigtp/*.env") + glob.glob("/var/lib/gaemigtp-news/*.env") if f not in files]
lab = {}
for f in files:
    st, v = read_key(f); lab[f] = label(v) if st == "key" and v else st
emit("ENV_FILES", lab)
units = {}
for u in sorted(glob.glob("/etc/systemd/system/gaemigtp*.service")):
    try: text = open(u, encoding="utf-8").read()
    except OSError as e: units[u] = "unreadable"; continue
    envs = [x.strip().lstrip("-") for x in re.findall(r"^EnvironmentFile=(.*)$", text, re.M)]
    ex = re.findall(r"^ExecStart=(.*)$", text, re.M)
    name = u.rsplit("/", 1)[1]
    act = subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True).stdout.strip()
    units[name] = {"env": {e: lab.get(e, "?") for e in envs}, "exec": [x.split("/")[-1][-60:] for x in ex], "active": act}
emit("UNITS", units)
for f in ("/opt/gaemigtp-news/app/backend/services/news_signal_enrichment.py", "/opt/gaemigtp-news/app/backend/us_news_ai_daily.py"):
    try:
        lines = open(f, encoding="utf-8").read().splitlines()
        hits = [l.strip()[:140] for l in lines if re.search(r"qwen|gpt-oss|MODEL\s*=|api\.groq\.com", l)]
        users = subprocess.run(["grep", "-rIl", f.rsplit("/", 1)[1][:-3], "/opt/gaemigtp-news/app/backend", "/opt/gaemigtp-news/app/app.py"], capture_output=True, text=True).stdout.split()
        emit("LEFTOVER_FILE", {"path": f, "model_lines": hits[:8], "imported_by": users[:8],
             "mtime": subprocess.run(["stat", "-c", "%y", f], capture_output=True, text=True).stdout.strip()})
    except OSError as e: emit("LEFTOVER_FILE", {"path": f, "error": type(e).__name__})
ps = subprocess.run(["ps", "-eo", "user,etime,args"], capture_output=True, text=True).stdout
emit("PYTHON_PROCESSES", [l[:160] for l in ps.splitlines() if "python" in l or "gunicorn" in l])
if env_key:
    body = {"model": "qwen/qwen3.8-27b", "messages": [{"role": "user", "content": "ok"}],
            "max_completion_tokens": 1, "temperature": 0, "reasoning_effort": "none", "stream": False}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + env_key, "Content-Type": "application/json", "User-Agent": "gaemigtp-limit-check/1"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r: hdr, status = r.headers, r.status
    except urllib.error.HTTPError as e: hdr, status = e.headers, e.code
    emit("QWEN_PROBE", {"status": status, **{h: hdr.get(h) for h in (
        "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests",
        "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens")}})
