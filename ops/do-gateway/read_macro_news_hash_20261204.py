"""Read-only: hash of the deployed macro news collector, and whether it skips ticker headlines."""
import hashlib
from pathlib import Path
p = Path("/opt/gaemigtp-news/app/backend/us_macro_news.py")
raw = p.read_bytes()
print("SHA256", hashlib.sha256(raw).hexdigest())
print("HAS_TICKER_SKIP", b'if labels.get("tickers"):' in raw)
print("MTIME", p.stat().st_mtime)
