"""Read-only: list env variable NAMES (never values) in the news worker env files, to see if a TradingView API key exists."""
import pathlib, re
for path in sorted(pathlib.Path("/var/lib/gaemigtp-news").glob("*.env")) + [pathlib.Path("/etc/gaemigtp-news/news-worker.env")]:
    try:
        names = [m.group(1) for m in (re.match(r"^(?:export\s+)?([A-Z0-9_]+)\s*=", l.strip()) for l in path.read_text().splitlines()) if m]
    except Exception as exc:
        print("ENVFILE %s unreadable %s" % (path, type(exc).__name__)); continue
    print("ENVFILE %s: %s" % (path, ", ".join(names)), flush=True)
