"""Read-only: per heatmap industry, Kiwoom trading-value order (usa20540) vs current market-cap picks."""
import json, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.providers.kiwoom_us_industries import fetch_us_industry_maps, fetch_us_industry_stocks
maps = fetch_us_industry_maps()
for item in maps["heatmap"]["items"]:
    codes = item.get("codes") or ([item.get("code")] if item.get("code") else [])
    if not codes:
        print("SECTOR", item.get("key"), "no_codes"); continue
    try:
        rows = fetch_us_industry_stocks(codes, "value", limit=12)["items"]
        top = [f"{r['symbol']}:{round((r.get('trading_value') or 0)/1e6)}M" for r in rows[:6]]
        print("SECTOR", item.get("key"), item.get("name"), len(rows), " ".join(top))
    except Exception as exc:
        print("SECTOR", item.get("key"), "error", type(exc).__name__, str(exc)[:80])
