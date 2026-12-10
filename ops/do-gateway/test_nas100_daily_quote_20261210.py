"""Read-only check of the exact TradingView NAS100 chart symbol's daily return."""
import json
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.us_market_ai import tv_quote

symbol = "FOREXCOM:NSXUSD"
try:
    quote = tv_quote(symbol)
    if not isinstance(quote, dict):
        print("NAS100_QUOTE=" + json.dumps({"ok": False, "reason": "quote_unavailable"}), flush=True)
        raise SystemExit(2)
    fields = {
        "ok": True,
        "symbol": symbol,
        "price": quote.get("price"),
        "change": quote.get("change"),
        "change_pct": quote.get("change_pct"),
        "session": quote.get("session"),
        "at": quote.get("at"),
    }
    print("NAS100_QUOTE=" + json.dumps(fields, ensure_ascii=False), flush=True)
except Exception as exc:
    print("NAS100_QUOTE=" + json.dumps({"ok": False, "error": type(exc).__name__}), flush=True)
    raise SystemExit(2)
