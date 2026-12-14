#!/usr/bin/env python3
"""Read-only listing of current saved FinancialJuice wire headlines."""
import json, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job
state = job.read_state()
items = [x for x in state.get("items", []) if isinstance(x, dict) and x.get("source") == "FinancialJuice"]
items.sort(key=lambda x: str(x.get("published_at") or ""), reverse=True)
rows=[]
for x in items:
    rows.append({
        "id": x.get("id"),
        "published_at": x.get("published_at"),
        "title_en": job.clean(x.get("title_en") or ""),
        "title_ko": job.clean(x.get("title") or ""),
        "headline_keyword": x.get("headline_keyword") or "",
        "headline_keyword_generated_at": x.get("headline_keyword_generated_at"),
    })
print("SAVED_WIRE_ROWS=" + json.dumps(rows, ensure_ascii=False))
