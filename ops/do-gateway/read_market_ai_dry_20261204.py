"""Read-only: print the market AI dry-run output file and the service's recent log."""
import json, subprocess
try:
    d = json.load(open("/var/lib/gaemigtp-news/us-market-ai-dry.json", encoding="utf-8"))
    print("GENERATED", d.get("generated_at"))
    ctx = d.get("context") or {}
    print("QUOTES", json.dumps(ctx.get("quotes"), ensure_ascii=False))
    print("SECTORS", json.dumps(ctx.get("sectors"), ensure_ascii=False)[:1500])
    print("ECON", json.dumps(ctx.get("econ"), ensure_ascii=False))
    print("STOCK_REASONS", json.dumps(ctx.get("stock_reasons"), ensure_ascii=False))
    for r in d.get("results") or []:
        print("=" * 20, r.get("asset"), r.get("status"), r.get("diagnostics"), "tokens", r.get("tokens"))
        print("TITLE", r.get("title"), "| #" + str(r.get("hashtag")), "|", r.get("confidence"), r.get("source_ids"))
        for l in r.get("lines") or []:
            print(" *", l)
        for a in r.get("articles") or []:
            print("  ART", a.get("published_at"), a.get("body"), a.get("title"))
        if r.get("problems"): print("PROBLEMS", r["problems"])
        if r.get("error"): print("ERROR", r["error"])
except Exception as exc:
    print("NO_FILE", type(exc).__name__, exc)
out = subprocess.run(["journalctl", "-u", "gaemigtp-us-market-ai.service", "-n", "30", "--no-pager"], capture_output=True, text=True)
print(out.stdout[-3000:], out.stderr[-500:])
