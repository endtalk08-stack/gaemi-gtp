"""Copy the Kiwoom US trading-value TOP100 ranking (no prices) to R2.

Reads the local file the Kiwoom collector writes and uploads only rank, symbol,
name and exchange. It never calls Kiwoom and never touches quote code.
Uploads only when captured_at changes.
"""
import json
import os
import re
import tempfile
from pathlib import Path

SOURCE_PATH = Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json")
STATE_PATH = Path("/var/lib/gaemigtp-news/us-top100-r2-state.json")
OBJECT_KEY = "news/stocks/us/TOP100.json"
SYMBOL = re.compile(r"^[A-Z][A-Z0-9.-]{0,14}$")


def build_payload(source):
    if not isinstance(source, dict) or not isinstance(source.get("items"), list):
        raise ValueError("invalid_top100_source")
    captured_at = source.get("captured_at")
    if not isinstance(captured_at, str) or not captured_at:
        raise ValueError("missing_captured_at")
    items = []
    for row in source["items"]:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip().upper()
        name = str(row.get("name") or "").strip()
        rank = row.get("rank")
        if not SYMBOL.match(symbol) or not name or not isinstance(rank, int) or rank < 1:
            continue
        items.append({"rank": rank, "symbol": symbol, "name": name,
                      "exchange": str(row.get("exchange") or "")})
    items.sort(key=lambda r: r["rank"])
    items = items[:100]
    if len(items) < 10:
        raise ValueError("too_few_top100_rows")
    return {"schema_version": 1, "market": "US", "rank_type": "trading_value",
            "source": "kiwoom", "captured_at": captured_at, "count": len(items), "items": items}


def publish_top100(*, source_path=SOURCE_PATH, state_path=STATE_PATH, upload=None):
    source = json.loads(Path(source_path).read_text(encoding="utf-8"))
    payload = build_payload(source)
    try:
        last = json.loads(Path(state_path).read_text(encoding="utf-8")).get("captured_at")
    except (OSError, ValueError, AttributeError):
        last = None
    if last == payload["captured_at"]:
        return "unchanged"
    if upload is None:
        from backend.us_macro_news import upload_json as upload
    upload(payload, OBJECT_KEY)  # raises on failure
    state_path = Path(state_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(state_path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"captured_at": payload["captured_at"]}, handle)
    os.replace(tmp, state_path)
    return "uploaded"
