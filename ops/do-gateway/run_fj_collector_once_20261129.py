"""Run the US macro + FinancialJuice collector once and print what it published and the translation budget."""
import json, os, pathlib, re, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
for name in ("r2.env", "translate.env"):
    path = pathlib.Path("/var/lib/gaemigtp-news") / name
    if path.exists():
        for line in path.read_text().splitlines():
            m = re.match(r"^(?:export\s+)?([A-Z0-9_]+)\s*=\s*(.*)$", line.strip())
            if m:
                os.environ[m.group(1)] = m.group(2).strip().strip("'\"")
import backend.us_macro_news as job
print("RESULT", job.run(), flush=True)
state = job.read_state()
print("BUDGET", json.dumps(state.get("translate_budget"), ensure_ascii=False), flush=True)
for row in [r for r in state.get("items") or [] if r.get("source") == "FinancialJuice"][:15]:
    print("FJ %s | %s | %s | %s | %s" % (row["published_at"][5:16], row.get("category"), row.get("title"),
          ",".join(row.get("tickers") or []), ",".join(row.get("markets") or [])), flush=True)
