"""Read-only: dump TOP100 ranking and local US AI analysis files for a screen preview."""
import json
from pathlib import Path
base = Path("/var/lib/gaemigtp-news")
print("TOP100JSON " + json.dumps(json.loads((base / "kiwoom-us-top100-news.json").read_text(encoding="utf-8")), ensure_ascii=False))
for p in sorted(base.glob("*ai*")):
    print("AIFILE", p.name, p.stat().st_size)
for p in sorted(base.glob("*ai*.json")):
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        continue
    items = d.get("items") if isinstance(d, dict) else None
    if isinstance(items, list) and items and isinstance(items[0], dict) and "symbol" in items[0]:
        print("AIJSON " + p.name + " " + json.dumps(d, ensure_ascii=False))
