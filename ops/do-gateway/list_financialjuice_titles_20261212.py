#!/usr/bin/env python3
"""Read-only listing of recent FinancialJuice English source titles for translation testing."""
import datetime as dt
import json
import re
from pathlib import Path

path = Path("/var/lib/gaemigtp-news/us-macro-news-state.json")
state = json.loads(path.read_text(encoding="utf-8"))
now = dt.datetime.now(dt.timezone.utc)
exclude = re.compile(r"\b(?:analyst|price target|target price|rating|upgrade|downgrade|EPS|earnings|revenue|quarterly results|financial results|guidance)\b", re.I)
categories = [
    ("FED", re.compile(r"\b(?:Fed|Federal Reserve|FOMC|Powell|Waller|Cook|Bowman|Barkin|Goolsbee|Kashkari|Bostic|Daly|Williams|Jefferson|Miran|Warsh|Musalem|Hammack|Schmid)\b", re.I)),
    ("GOV_POLICY", re.compile(r"\b(?:White House|Trump|US Treasury|Treasury Department|Commerce Department|US Senate|Senate|House|Congress|USTR|SEC|FTC|DOJ|Pentagon|US lawmakers|lawmakers|government|President)\b", re.I)),
    ("COMPANY_PRODUCT", re.compile(r"\b(?:launch(?:es|ed|ing)?|unveil(?:s|ed|ing)?|release(?:s|d)?|introduc(?:e|es|ed|ing)|rolls? out|rollout|open(?:s|ed|ing)?|expand(?:s|ed|ing)?|deploy(?:s|ed|ing)?|develop(?:s|ed|ing)?|platform|product|service)\b", re.I)),
    ("MNA_CONTRACT", re.compile(r"\b(?:merger|acquisition|acquires?|acquired|buyout|takeover|contract|agreement|deal|bid|stake|purchase|approved|approval|awarded|award|partners? with|to acquire|to buy)\b", re.I)),
    ("GEO_INCIDENT", re.compile(r"\b(?:attack|strike|missile|drone|tanker|ship|vessel|Hormuz|Iran|Israel|Ukraine|Russia|Yemen|Houthi|Gaza|war|military|explosion|fire|crash|incident|UKMTO|NATO|China|Taiwan|sanctions?)\b", re.I)),
]
rows = []
for row in state.get("items", []):
    if not isinstance(row, dict) or row.get("source") != "FinancialJuice":
        continue
    title = str(row.get("title_en") or "").strip()
    if not title or exclude.search(title):
        continue
    if (row.get("rule_category") or row.get("category")) in {"실적", "투자의견"}:
        continue
    try:
        published = dt.datetime.fromisoformat(str(row.get("published_at", "")).replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        continue
    age = now - published.astimezone(dt.timezone.utc)
    if age < dt.timedelta(0) or age > dt.timedelta(days=3):
        continue
    rows.append({
        "id": str(row.get("id") or ""),
        "title": title,
        "published_at": published.isoformat(),
        "url": str(row.get("url") or ""),
    })
rows.sort(key=lambda x: x["published_at"], reverse=True)
print("STATE_ITEMS=" + str(len(state.get("items", []))))
print("ELIGIBLE_FINANCIALJUICE_TITLES=" + str(len(rows)))
for label, pattern in categories:
    found = [row for row in rows if pattern.search(row["title"])]
    print("\nCATEGORY=" + label + " COUNT=" + str(len(found)))
    for row in found[:5]:
        print(json.dumps(row, ensure_ascii=False))
print("\nRECENT_UNCLASSIFIED_SAMPLE")
for row in rows[:25]:
    print(json.dumps(row, ensure_ascii=False))
