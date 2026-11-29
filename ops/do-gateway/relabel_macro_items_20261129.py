"""Owner approved (2026-11-29): apply the current rules to already published macro / FinancialJuice
items — 소분류, 관련 이슈/종목/시장. Titles and texts are not changed; nothing is deleted."""
import datetime as dt, os, pathlib, re, sys, collections
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in pathlib.Path("/var/lib/gaemigtp-news/r2.env").read_text().splitlines():
    m = re.match(r"^(?:export\s+)?(R2_[A-Z_]+)\s*=\s*(.*)$", line.strip())
    if m:
        os.environ[m.group(1)] = m.group(2).strip().strip("'\"")
import backend.us_macro_news as job
from backend import news_rules as rules
SHORT = {"연준·금리": "연준", "정책·규제": "정책", "경제지표": "지표"}
state = job.read_state()
items = state.get("items") or []
count = collections.Counter()
for row in items:
    title_en = row.get("title_en") or ""
    before = (row.get("category"), row.get("issues"), row.get("tickers"), row.get("markets"))
    if row.get("source") == "FinancialJuice":
        labels = rules.classify(title_en)
        if labels:
            row.update(labels)
        else:
            # Not tied to a market by today's rules: keep the item, give the closest 소분류.
            row["category"] = next((name for name, pattern in rules.MARKET_RULES if pattern.search(title_en)),
                                   SHORT.get(row.get("category"), row.get("category")))
            row["issues"] = rules.issues_in(title_en)
            row["tickers"] = rules.tickers_in(title_en)
            row["markets"] = rules.markets_for(row["category"], title_en)
    else:
        row["category"] = SHORT.get(row.get("category"), row.get("category"))
        row["issues"] = row.get("issues") or rules.issues_in(title_en)
        row["tickers"] = row.get("tickers") or rules.tickers_in(title_en)
        row["markets"] = row.get("markets") or rules.markets_for(row["category"], title_en)
    after = (row.get("category"), row.get("issues"), row.get("tickers"), row.get("markets"))
    count["changed" if after != before else "same"] += 1
    print("%s | %s | %s | %s | %s | %s | %s" % (row.get("published_at", "")[5:16], row.get("source"), row.get("category"),
          ",".join(row.get("issues") or []), ",".join(row.get("tickers") or []), ",".join(row.get("markets") or []),
          (row.get("title") or "")[:40]), flush=True)
job.upload_json({"ok": True, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "items": items}, job.OBJECT_KEY)
state["items"] = items
job.write_state(state)
print("RELABELED", dict(count), "total", len(items), flush=True)
