"""Write functions/_lib/stock-taxonomy.js from backend/data/stock_sector_theme.json.

The Pages deploy ships only frontend/ and functions/, so the site reads a generated copy.
Run after editing the table:  python3 scripts/build_stock_taxonomy_js.py
tests/test_stock_sector_theme.py fails when the copy is out of date.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "backend/data/stock_sector_theme.json"
TAXONOMY = ROOT / "backend/data/sector_theme.json"
OUT = ROOT / "functions/_lib/stock-taxonomy.js"


def render():
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    taxonomy = json.loads(TAXONOMY.read_text(encoding="utf-8"))
    sectors = {row["id"]: row["label"] for row in taxonomy["sectors"]}
    themes = {row["id"]: row["label"] for row in taxonomy["themes"]}
    lines = [
        "// Generated from backend/data/stock_sector_theme.json by scripts/build_stock_taxonomy_js.py.",
        "// Do not edit by hand: change the table and run the script.",
        "export const STOCK_TAXONOMY_VERSION = %s;" % json.dumps(table["taxonomy_version"]),
        "export const STOCK_SECTOR_LABELS = %s;" % json.dumps(sectors, ensure_ascii=False),
        "export const STOCK_TAXONOMY = {",
    ]
    for row in table["stocks"]:
        sector = row["primary_sector_id"]
        entry = {"s": [sector, sectors[sector]], "t": [[t, themes[t]] for t in row["theme_ids"]]}
        lines.append("  %s: %s," % (json.dumps(row["ticker"]), json.dumps(entry, ensure_ascii=False)))
    lines.append("};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(OUT.relative_to(ROOT))
