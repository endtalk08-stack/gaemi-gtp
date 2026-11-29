"""Read-only: print the TradingView worker loop settings (interval, mode handling) from its source."""
import pathlib, re
code = pathlib.Path("/opt/gaemigtp-news/app/backend/tradingview_news_worker.py").read_text(errors="replace")
for i, line in enumerate(code.splitlines(), 1):
    if re.search(r"INTERVAL|MODE|basic_test|sleep|while |requests_per|quota|limit|def ", line):
        print("L%03d %s" % (i, line.rstrip()[:170]), flush=True)
