"""Read-only: env NAMES (no values) of the TradingView worker, whether the key is set, its mode and polling interval."""
import re, pathlib
env = pathlib.Path("/etc/gaemigtp/news-worker.env")
try:
    pairs = [re.match(r"^(?:export\s+)?([A-Z0-9_]+)\s*=\s*(.*)$", l.strip()) for l in env.read_text().splitlines()]
    pairs = [m for m in pairs if m]
    print("ENV_NAMES " + ", ".join(m.group(1) for m in pairs), flush=True)
    for m in pairs:
        if m.group(1) == "TRADINGVIEW_API_KEY":
            print("TV_KEY_SET %s (length %d)" % (bool(m.group(2).strip()), len(m.group(2).strip().strip("'\""))), flush=True)
        if m.group(1).startswith("TRADINGVIEW_") and "KEY" not in m.group(1):
            print("SETTING %s=%s" % (m.group(1), m.group(2)[:40]), flush=True)
except Exception as exc:
    print("ENV unreadable " + type(exc).__name__, flush=True)
code = pathlib.Path("/opt/gaemigtp-news/app/backend/tradingview_news_worker.py").read_text(errors="replace")
for pat in (r".*TRADINGVIEW_NEWS_MODE.*", r".*(sleep|INTERVAL|interval|POLL|poll)[^\n]*", r".*def main[^\n]*"):
    for line in re.findall(pat, code)[:6]:
        print("CODE " + line.strip()[:160], flush=True)
print("DOC " + (code.split('"""')[1][:600] if '"""' in code else code[:300]).replace("\n", " | "), flush=True)
