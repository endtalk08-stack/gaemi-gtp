"""Generate the read-only Pages copy of the ETF profile registry."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "backend/data/us/etf_profiles.json"
OUT = ROOT / "functions/_lib/us-etf-profiles.js"


def render():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    return (
        "// Generated from backend/data/us/etf_profiles.json by scripts/build_us_etf_profiles_js.py.\n"
        + "export const US_ETF_REGISTRY = " + json.dumps(data, ensure_ascii=False, indent=2, separators=(",", ": ")) + ";\n"
        + "export const US_ETF_INTROS = Object.freeze(Object.fromEntries(US_ETF_REGISTRY.items.map(row => [row.ticker, row.broadcast_intro])));\n"
    )


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(OUT.relative_to(ROOT))
