"""Read-only: is the macro/FinancialJuice collector running, and what did it last keep."""
import json, pathlib, subprocess
sh = lambda c: subprocess.run(c, shell=True, capture_output=True, text=True).stdout.replace("\n", " | ")
print("TIMER " + sh("systemctl list-timers gaemigtp-us-macro-news.timer --no-pager | head -2"), flush=True)
print("SVC " + sh("systemctl show gaemigtp-us-macro-news.service -p Result -p ExecMainExitTimestamp -p ExecMainStatus"), flush=True)
s = json.loads(pathlib.Path("/var/lib/gaemigtp-news/us-macro-news-state.json").read_text())
print("BUDGET " + json.dumps(s.get("translate_budget"), ensure_ascii=False), flush=True)
fj = [r for r in s.get("items") or [] if r.get("source") == "FinancialJuice"]
print("FJ_NEWEST " + (fj[0]["published_at"] if fj else "-") + " total_items=%d" % len(s.get("items") or []), flush=True)
