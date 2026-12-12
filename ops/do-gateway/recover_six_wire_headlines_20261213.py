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

GENERATED = json.loads("{\"results\":{\"028573f08040f19a\":{\"title\":\"예멘 후티 반군이 사우디아라비아 동서 송유관의 펌프장을 공격했다\",\"headline_keyword\":\"예멘 후티 반군, 사우디 송유관 공격\",\"provider\":\"gemini\",\"translated_at\":\"2026-12-12T23:40:16.385521+00:00\"},\"2d112bf717445779\":{\"title\":\"예멘 후티 반군이 사우디아라비아 제다 항구를 공격했다\",\"headline_keyword\":\"예멘 후티 반군, 사우디 제다 항구 공격\",\"provider\":\"gemini\",\"translated_at\":\"2026-12-12T23:40:16.385521+00:00\"},\"16ae3a363fa7486f\":{\"title\":\"캐나다와 인도가 포괄적 자유무역협정 협상을 타결했다\",\"headline_keyword\":\"캐나다·인도, 자유무역협정 타결\",\"provider\":\"gemini\",\"translated_at\":\"2026-12-12T23:40:16.385521+00:00\"},\"f4ab298e97269f54\":{\"title\":\"이스라엘 총리가 론 프로서를 차기 주미 이스라엘 대사로 임명했다\",\"headline_keyword\":\"이스라엘, 차기 주미 대사 임명\",\"provider\":\"gemini\",\"translated_at\":\"2026-12-12T23:40:16.385521+00:00\"},\"f2e1287e670edcc0\":{\"title\":\"인도 정부가 캐나다와 포괄적 경제동반자 협정 협상을 마무리했다\",\"headline_keyword\":\"인도·캐나다, 경제동반자 협정 마무리\",\"provider\":\"gemini\",\"translated_at\":\"2026-12-12T23:40:16.385521+00:00\"},\"4e460b910ef9b508\":{\"title\":\"인도 정부가 캐나다와의 무역 협정을 통해 2030년까지 양국 교역액 700억 캐나다 달러를 목표로 한다\",\"headline_keyword\":\"인도·캐나다, 2030년 교역액 700억 달러 목표\",\"provider\":\"gemini\",\"translated_at\":\"2026-12-12T23:40:16.385521+00:00\"}},\"missing\":[],\"provider\":\"gemini\",\"quota\":{\"day\":\"2026-12-12\",\"requests\":1,\"tokens\":982,\"request_times\":[1797118814.864484],\"token_events\":[{\"at\":1797118814.864484,\"input_tokens\":466,\"total_tokens\":982}],\"disabled\":false,\"disabled_reason\":\"\"}}")

def main():
    # Avoid concurrent changes with the existing five-minute production timer.
    for i in range(25):
        if safe_window(65):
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
    if not safe_window(40):
        raise SystemExit("TIMER_WINDOW_TOO_SHORT")
    with tempfile.TemporaryDirectory(prefix="wire-recovery-") as tmp:
        temp_state=Path(tmp)/"state.json"
        generated=GENERATED["results"]
        provider=GENERATED["provider"]
        # Account for the actual one-off Gemini call, without resetting any live quota.
        quota=job._gemini_quota(state,now)
        used=GENERATED["quota"]
        if quota["day"]==used["day"]:
            quota["requests"]+=used["requests"]
            quota["tokens"]+=used["tokens"]
            quota["request_times"].extend(used["request_times"])
            quota["token_events"].extend(used["token_events"])
            if quota["tokens"]>=job.GEMINI_DAILY_TOKEN_LIMIT:
                quota["disabled"]=True
                quota["disabled_reason"]="daily_tokens"
            if quota["requests"]>=job.GEMINI_DAILY_REQUEST_LIMIT:
                quota["disabled"]=True
                quota["disabled_reason"]="daily_requests"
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
        if recovered:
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
