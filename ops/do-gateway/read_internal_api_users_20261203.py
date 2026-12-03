"""Read-only: who connects to the internal quote API (127.0.0.1:8765) over 60 seconds, and configs naming it."""
import subprocess, time, glob, collections
seen = collections.Counter()
for _ in range(30):
    out = subprocess.run(["ss", "-tnp", "state", "established", "( dport = :8765 or sport = :8765 )"], capture_output=True, text=True).stdout
    for line in out.splitlines()[1:]:
        seen[" ".join(line.split()[2:4])] += 1
    time.sleep(2)
print("CONNECTIONS_60S", dict(seen) or "none")
hits = []
for pattern in ("/etc/systemd/system/*", "/etc/cloudflared/*", "/etc/nginx/**/*", "/opt/gaemigtp-news/app/backend/**/*.py", "/usr/local/sbin/*", "/etc/gaemigtp/*"):
    for path in glob.glob(pattern, recursive=True):
        try:
            text = open(path, errors="ignore").read()
        except (OSError, IsADirectoryError):
            continue
        if "8765" in text:
            hits.append(path)
print("FILES_NAMING_8765", hits)
print("LISTEN", subprocess.run(["ss", "-ltn"], capture_output=True, text=True).stdout)
