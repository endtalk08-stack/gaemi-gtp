#!/usr/bin/env python3
"""Read-only: which server services load GROQ_API_KEY, whether they share one key
(equality only, values never printed), and the live Groq request limit for qwen.
Makes exactly ONE tiny qwen request (max 1 output token) to read rate-limit headers."""
import glob, hashlib, json, re, subprocess, urllib.request, urllib.error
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
                    return v.strip() or None
        return None
    except (OSError, UnicodeError) as e:
        return "UNREADABLE:" + type(e).__name__
env_files = sorted(set(glob.glob("/etc/gaemigtp/*.env") + glob.glob("/var/lib/gaemigtp-news/*.env")))
labels, groups, keys = {}, {}, {}
for f in env_files:
    v = read_key(f)
    if v is None: labels[f] = "no_groq_key"
    elif v.startswith("UNREADABLE:"): labels[f] = v
    else:
        d = hashlib.sha256(v.encode()).digest()
        groups.setdefault(d, "KEY_" + "ABCDEFGH"[len(groups)])
        labels[f] = groups[d]; keys[groups[d]] = v
emit("ENV_FILES_GROQ_KEY_GROUP", labels)
units = {}
for u in sorted(glob.glob("/etc/systemd/system/*.service")):
    try: text = open(u, encoding="utf-8").read()
    except OSError: continue
    envs = [x.strip().lstrip("-") for x in re.findall(r"^EnvironmentFile=(.*)$", text, re.M)]
    execs = re.findall(r"^ExecStart=(.*)$", text, re.M)
    hit = sorted({labels.get(e) for e in envs if labels.get(e, "").startswith("KEY_")})
    if hit or "groq" in text.lower():
        name = u.rsplit("/", 1)[1]
        act = subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True).stdout.strip()
        units[name] = {"key_groups": hit, "exec": [e[-90:] for e in execs], "active": act}
emit("SERVICES_WITH_GROQ_KEY", units)
t = subprocess.run(["systemctl", "list-timers", "--all", "--no-pager"], capture_output=True, text=True).stdout
emit("TIMERS", [l for l in t.splitlines() if "gaemigtp" in l])
q = subprocess.run(["grep", "-rIl", "-E", "qwen|api.groq.com", "/opt/gaemigtp-news/app/backend", "/opt/gaemigtp-news/app/app.py"], capture_output=True, text=True).stdout
emit("APP_FILES_CALLING_GROQ_OR_QWEN", q.split())
cr = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
emit("CRONTAB_LINES", len([l for l in cr.stdout.splitlines() if l.strip() and not l.startswith("#")]))
key = read_key("/etc/gaemigtp/news-worker.env")
emit("PROBE_KEY_GROUP", labels.get("/etc/gaemigtp/news-worker.env"))
if key and not key.startswith("UNREADABLE:"):
    body = {"model": "qwen/qwen3.8-27b", "messages": [{"role": "user", "content": "ok"}],
            "max_completion_tokens": 1, "temperature": 0, "reasoning_effort": "none", "stream": False}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "gaemigtp-limit-check/1"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r: hdr, status = r.headers, r.status
    except urllib.error.HTTPError as e: hdr, status = e.headers, e.code
    emit("QWEN_PROBE", {"status": status, **{h: hdr.get(h) for h in (
        "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests",
        "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens")}})
