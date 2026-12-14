#!/usr/bin/env python3
"""Read-only audit of saved FinancialJuice macro/indicator wire headlines."""
import json, re, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

state = job.read_state()
items = [x for x in state.get("items", []) if isinstance(x, dict)]
wire = [x for x in items if x.get("source") == "FinancialJuice"]
indicator = re.compile(
    r"\\b(?:tankan|business sentiment|sentiment index|capital spending|capital expenditure|"
    r"fixed asset investment|industrial production|industrial output|manufacturing|"
    r"consumer prices?|producer prices?|cpi|ppi|pmi|gdp|gross domestic product|"
    r"retail sales|trade balance|exports?|imports?|unemployment|employment|wages?|"
    r"inflation|consumer confidence|business confidence|economic sentiment|"
    r"housing|house prices?|property prices?|new loans|money supply|credit growth|"
    r"foreign reserves|fx reserves|current account|budget deficit|fiscal balance|"
    r"industrial profits?|vehicle sales|car sales|factory orders|capacity utilization|"
    r"capacity utilisation|bank lending|loan growth|mortgage|construction output)\\b|"
    r"경기판단|업황판단|설비투자|고정자산투자|산업생산|소비자물가|생산자물가|"
    r"구매관리자지수|국내총생산|경제성장률|소매판매|무역수지|수출|수입|실업률|"
    r"고용|임금|물가|주택가격|부동산가격|신규대출|통화량|외환보유액|재정적자",
    re.I,
)
event = re.compile(
    r"\\b(?:actual|forecast|expected|expect|expects|expecting|estimate|estimates|"
    r"index|indices|remains?|unchanged|rose|rises?|fell|falls?|declined|declines?|"
    r"increased|increases?|decreased|decreases?|growth|contraction|surged|slowed|"
    r"revised|preliminary|final|flash|reported|reports?|shows?|showed|stood|"
    r"to fall|to rise|to increase|to decline|year[- ]on[- ]year|month[- ]on[- ]month|"
    r"yoy|mom|qoq)\\b|[+−-]?\\d+(?:[.,]\\d+)?\\s*%?",
    re.I,
)
rows=[]
for row in wire:
    en = job.clean(row.get("title_en") or "")
    ko = job.clean(row.get("title") or "")
    text = en + " " + ko
    if indicator.search(text) and event.search(text):
        rows.append({
            "id": row.get("id"),
            "published_at": row.get("published_at"),
            "title_en": en,
            "title_ko": ko,
            "headline_keyword": row.get("headline_keyword") or "",
            "matched_existing_filter": bool(job.economic_indicator_release(row)),
            "category": row.get("category"),
        })
print("AUDIT_COUNTS=" + json.dumps({
    "state_items": len(items), "financialjuice_items": len(wire),
    "indicator_candidates": len(rows),
    "current_filter_matches": sum(1 for x in rows if x["matched_existing_filter"])
}, ensure_ascii=False))
print("CANDIDATES=" + json.dumps(rows, ensure_ascii=False))
