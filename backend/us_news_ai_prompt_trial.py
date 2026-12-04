"""Owner prompt trial (2026-12-05): the trading-value TOP5 only, nothing published or saved.

Same path as the daily analysis (stored 24-hour news -> latest 10 -> bodies -> one
Groq request with the saved JSON schema), with the trial prompt in
backend/data/us/stock_move_prompt_trial_20261205.json. Prints each raw answer.
"""
import json
import sys
import time
from pathlib import Path

from backend import us_news_ai_daily as job

TRIAL_PROMPT = json.loads((Path(__file__).resolve().parent / "data" / "us" /
                           "stock_move_prompt_trial_20261205.json").read_text(encoding="utf-8"))["system_prompt"]


def main(count=5):
    job.SYSTEM_PROMPT = TRIAL_PROMPT          # this process only; the saved daily prompt is untouched
    profiles = job.intro_map(job.read_state().get("profiles") or {}, job.read_manual_intros())
    for index, stock in enumerate(job.read_top20()[:count]):
        if index:
            time.sleep(job.PACE_SECONDS)
        raw = job.read_stored_news(stock["symbol"])
        articles = job.attach_bodies(job.select_articles(stock, raw))
        out = {"trial": True, "symbol": stock["symbol"], "name": stock["name"],
               "change_pct": stock.get("change_pct"), "stored": len(raw), "articles": len(articles),
               "bodies": sum(1 for a in articles if a.get("body"))}
        if articles:
            try:
                answer, tokens = job.call_groq(job.build_user_message(stock, articles, profiles.get(stock["symbol"])))
                out.update(answer=answer, tokens=tokens)
            except Exception as exc:
                out["error"] = str(exc) or type(exc).__name__
        out["sources"] = [a["title"] for a in articles]
        print("[prompt-trial] " + json.dumps(out, ensure_ascii=False), flush=True)
    print("[prompt-trial] done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
