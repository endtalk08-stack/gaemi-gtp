"""Read-only: locate the original stock AI analysis code on the server (gpt-oss callers, prompts, units)."""
import os, re, subprocess
roots = ["/opt/gaemigtp-news/app", "/opt/gaemigtp-news"]
seen = set()
for root in roots:
    for d, dirs, fs in os.walk(root):
        if "/venv" in d or "__pycache__" in d or "/." in d or "node_modules" in d:
            continue
        for f in fs:
            if not f.endswith((".py", ".json")):
                continue
            p = os.path.join(d, f)
            if p in seen:
                continue
            seen.add(p)
            try:
                src = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            if re.search(r"gpt-oss|api\.groq\.com", src):
                st = os.stat(p)
                import datetime
                print("FILE", p, datetime.datetime.utcfromtimestamp(st.st_mtime).isoformat()[:16], len(src))
                for i, line in enumerate(src.splitlines(), 1):
                    if re.search(r"gpt-oss|PROMPT\s*=|ISSUE|price_reason|direction", line):
                        print("   ", i, line.strip()[:150])
print("== units with ExecStart")
out = subprocess.run(["bash", "-c", "grep -l 'gaemigtp' /etc/systemd/system/*.service | xargs grep -H '^ExecStart'"], capture_output=True, text=True).stdout
print(out)
print(subprocess.run(["bash", "-c", "systemctl list-units 'gaemigtp*' --all --no-pager --plain | head -60"], capture_output=True, text=True).stdout)
