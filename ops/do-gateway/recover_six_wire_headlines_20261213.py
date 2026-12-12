"""One-time recovery of the six operator-approved missing wire headlines only."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

TARGETS = {
    "028573f08040f19a", "2d112bf717445779", "16ae3a363fa7486f",
    "f4ab298e97269f54", "f2e1287e670edcc0", "4e460b910ef9b508",
}
SERVICE = "gaemigtp-us-macro-news.service"
TIMER = "gaemigtp-us-macro-news.timer"

def prop(unit, name):
    return subprocess.check_output(["systemctl", "show", unit, "--property="+name, "--value"], text=True).strip()

def safe_window(seconds):
    if prop(SERVICE,"ActiveState") != "inactive":
        return False
    next_us = prop(TIMER,"NextElapseUSecMonotonic")
    if not next_us or next_us in ("0","infinity","n/a"):
        return False
    # systemctl's property is formatted as a duration; get numeric value via D-Bus.
    raw = subprocess.check_output(["busctl","get-property","org.freedesktop.systemd1",
        "/org/freedesktop/systemd1/unit/gaemigtp_2dus_2dmacro_2dnews_2etimer",
        "org.freedesktop.systemd1.Timer","NextElapseUSecMonotonic"],text=True).split()
    deadline = int(raw[-1])/1_000_000
    return deadline - time.monotonic() > seconds

def main():
    if not os.environ.get("GEMINI_API_KEY","").strip():
        raise SystemExit("GEMINI_KEY_MISSING")
    # Avoid concurrent changes with the existing five-minute production timer.
    for i in range(20):
        if safe_window(100):
            break
        time.sleep(4)
    else:
        raise SystemExit("NO_SAFE_TIMER_WINDOW")
    now=dt.datetime.now(dt.timezone.utc)
    feed=next(f for f in job.FEEDS if f[0]=="FinancialJuice")
    source,category,url,rule,summary=feed
    rows=job.parse_feed(job.fetch(url),source,category,rule,now,summary)
    state_path=Path(job.STATE_PATH)
    baseline=state_path.read_bytes()
    state=json.loads(baseline)
    items=state["items"]
    known={r["id"] for r in items}
    recent={r.get("repeat_key") for r in items if r.get("repeat_key") and now-dt.datetime.fromisoformat(r["published_at"])<=job.REPEAT_WINDOW}
    releases=job.own_releases()
    pending=[]
    for r in sorted(rows,key=lambda r:r["published_at"]):
        if r["id"] not in TARGETS or r["id"] in known:
            continue
        key=r.get("repeat_key")
        if (key and key in recent) or job.duplicate_of_own(r,releases):
            continue
        if key: recent.add(key)
        pending.append(r)
    if not pending:
        print("WIRE_RECOVERY_RESULT="+json.dumps({"published":[],"already_present":sorted(TARGETS&known),"missing":sorted(TARGETS-known)},ensure_ascii=False),flush=True)
        return
    if not safe_window(70):
        raise SystemExit("TIMER_WINDOW_TOO_SHORT")
    with tempfile.TemporaryDirectory(prefix="wire-recovery-") as tmp:
        temp_state=Path(tmp)/"state.json"
        generated,provider=job.generate_gemini_wire_keywords(pending,state=state,now=now,state_path=temp_state,translate_titles=True)
        if not generated and not (state.get("gemini_quota") or {}).get("disabled") and safe_window(45):
            generated,provider=job.generate_gemini_wire_keywords(pending,state=state,now=dt.datetime.now(dt.timezone.utc),state_path=temp_state,translate_titles=True)
        recovered=[]
        for r in pending:
            g=generated.get(r["id"],{})
            if not job.wire_title_ends_with_da(g.get("title")) or not g.get("headline_keyword"):
                continue
            r.update(title=g["title"],translation_provider="gemini",translated_at=g["translated_at"],
                     headline_keyword=g["headline_keyword"],headline_keyword_generated_at=g["translated_at"],
                     headline_keyword_includes_subject=True)
            r.pop("wire_subject",None)
            recovered.append(r)
        if state_path.read_bytes()!=baseline or not safe_window(15):
            raise SystemExit("LIVE_STATE_CHANGED_OR_TIMER_NEAR; NO_ARTICLE_WRITES")
        if recovered:
            # Preserve every existing row, apart from the normal 200-item retention boundary.
            merged=sorted(items+recovered,key=lambda r:r["published_at"],reverse=True)[:job.KEEP_ITEMS]
            job.upload_json({"ok":True,"generated_at":dt.datetime.now(dt.timezone.utc).isoformat(),"items":merged},job.OBJECT_KEY)
            state["items"]=merged
        if temp_state.exists() or recovered:
            job.write_state(state,state_path)
        report={"published":[{k:r[k] for k in ("id","title","headline_keyword","published_at","translated_at")} for r in recovered],
                "already_present":sorted(TARGETS&known),
                "missing":sorted(TARGETS-known-{r["id"] for r in recovered}),
                "quota_disabled":bool((state.get("gemini_quota") or {}).get("disabled")),
                "provider":provider,
                "retention_limit":job.KEEP_ITEMS}
        print("WIRE_RECOVERY_RESULT="+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":
    main()
