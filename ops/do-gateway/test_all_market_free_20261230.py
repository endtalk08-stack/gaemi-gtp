"""Private replay of the saved 2026-12-30 market-close source inputs.
No public writes, no deployed code edits, no paid fallback, one request per asset.
Resume only unattempted cases; respect normal production and three-minute pacing.
"""
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
from backend import kr_popular_full10_test as kr
from backend.us_news_shared import read_r2_json, published_at

KEY = "private/broadcast-popular/market-all-free-20261230.json"
ASSETS = ["sp500", "dow", "sox", "btc", "us10y", "dxy", "gold", "wti", "usdkrw", "kospi", "kosdaq"]
UNITS = ["gaemigtp-kr-sector-why-up.service", "gaemigtp-kr-popular-full10-test-18.service", "gaemigtp-kr-popular-full10-test-20.service", "gaemigtp-kr-market-close-ai.service", "gaemigtp-us-market-ai.service"]
def now():
    return dt.datetime.now(dt.timezone.utc)

def busy():
    for unit in UNITS:
        p = subprocess.run(["systemctl", "show", "-p", "ActiveState", "--value", unit], capture_output=True, text=True, timeout=10)
        if p.returncode or p.stdout.strip() not in ("inactive", "failed"):
            return unit
    return ""

def save(state):
    state["updated_at"] = now().isoformat()
    state["completed"] = all(a in state["results"] and state["results"][a].get("status") not in ("attempted",) for a in ASSETS)
    kr.private_upload(state, KEY)

def initialize():
    inputs = {}
    for key, prefix in [(m.MARKET_KEY, "2026-12-29"), ("news/ai/us/KRMARKET.json", "2026-12-30")]:
        data = read_r2_json(key)
        for row in data.get("items", []):
            a = row.get("asset")
            if a not in ASSETS or not str(row.get("generated_at", "")).startswith(prefix):
                continue
            inputs[a] = {"name": row["name"], "generated_at": row["generated_at"], "sources": row.get("sources", []),
                         "old_line_count": len(row.get("lines", [])),
                         "quote": {"change_pct": row["change_pct"], "change": row["change"]}}
    return {"mode": "private_market_replay_20261230", "model": m.MODEL, "inputs": inputs, "results": {}, "last_call_at": None, "completed": False}

def source_heads(asset, item):
    cutoff = dt.datetime.fromisoformat(item["generated_at"])
    raw = []
    for row in m.read_stored_market_news(asset):
        stamp = published_at(row)
        if stamp and stamp <= cutoff and cutoff - stamp <= dt.timedelta(hours=24):
            if asset in ("kospi", "kosdaq") and stamp.astimezone(m.KST).date() != cutoff.astimezone(m.KST).date():
                continue
            raw.append(row)
    by_url = {x.get("url"): x for x in raw}
    selected = []
    seen = set()
    # Prefer every originally cited article, preserving the exact source where available.
    for ref in item["sources"]:
        url = ref.get("url")
        if url and url not in seen:
            row = by_url.get(url) or {**ref, "description": ""}
            if published_at(row) and published_at(row) <= cutoff and m.title_ok(asset, row.get("title")):
                selected.append(row); seen.add(url)
    candidates, _ = m.select_naver(asset, raw, cutoff)
    for head in candidates:
        if len(selected) >= 3:
            break
        if head["url"] not in seen:
            selected.append(by_url[head["url"]]); seen.add(head["url"])
    heads, _ = m.collect_naver(asset, cutoff, fetch=lambda _: selected, limit=3)
    return cutoff, heads

def main():
    kr.storage_environment()
    assert "문장 수 제한 없이" in m.US_FREE_PROMPT
    assert m.MODEL == "openai/gpt-oss-120b"
    try:
        state = read_r2_json(KEY)
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
        state = initialize()
        save(state)
    assert state.get("mode") == "private_market_replay_20261230"
    if state.get("paused_quota"):
        print("MARKET_REPLAY_QUOTA_PAUSED", flush=True); return
    called = 0
    for asset in ASSETS:
        if asset in state["results"]: continue
        item = state["inputs"].get(asset)
        if not item:
            state["results"][asset] = {"status":"missing_original_snapshot"}; save(state); continue
        if called >= 3: break
        if busy():
            print("MARKET_REPLAY_DEFERRED_PRODUCTION_ACTIVE", flush=True); break
        last = state.get("last_call_at")
        if last:
            delay = m.PACE_SECONDS - (now() - dt.datetime.fromisoformat(last)).total_seconds()
            if delay > 0: time.sleep(delay)
        if busy():
            print("MARKET_REPLAY_DEFERRED_PRODUCTION_ACTIVE", flush=True); break
        cutoff, heads = source_heads(asset, item)
        sources = [{"title":x["title"], "url":x["url"], "body_chars":len(x.get("body") or ""), "published_at":x["_published"].isoformat()} for x in heads]
        record = {"name": item["name"], "old_line_count": item["old_line_count"], "source_count":len(heads), "sources":sources,
                  "original_cited_count":len(item["sources"])}
        if len(heads) != 3 or not any(len(h.get("body") or "") >= 300 for h in heads):
            record["status"]="insufficient_original_sources_or_body"
            state["results"][asset]=record; save(state); continue
        record["status"]="attempted"; record["called_at"]=now().isoformat()
        state["last_call_at"]=record["called_at"]; state["results"][asset]=record; save(state)
        called += 1
        try:
            answer, tokens = m.call_groq(m.build_user_message(asset, {asset:item["quote"]}, heads), system_prompt=m.US_FREE_PROMPT)
            problems = m.validate(answer, len(heads), free_lines=True)
            if not m.polite(answer): problems.append("tone")
            if isinstance(answer,dict) and m.percent_off(asset,item["quote"],answer): problems.append("number")
            status = "no_reason" if isinstance(answer,dict) and answer.get("keywords")==[] else ("ok" if not problems else "invalid")
            record.update(status=status, answer=answer, tokens=tokens, validation=problems)
        except Exception as exc:
            err = str(exc)
            record.update(status="error", error=type(exc).__name__+":"+err[:100])
            if err in ("groq_http_429", "groq_http_403", "groq_http_401", "groq_key_missing"):
                state["paused_quota"]=err
        save(state)
        print("MARKET_REPLAY="+json.dumps({"asset":asset,"status":record["status"],"sentences":len((record.get("answer") or {}).get("lines",[])),"tokens":record.get("tokens")},ensure_ascii=False), flush=True)
        if state.get("paused_quota"): break
    print("MARKET_REPLAY_PROGRESS="+json.dumps({"finished":len(state["results"]),"expected":len(ASSETS),"completed":state["completed"]},ensure_ascii=False),flush=True)
if __name__ == "__main__":
    main()
