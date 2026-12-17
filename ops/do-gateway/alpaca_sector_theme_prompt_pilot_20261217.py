"""One read-only, budget-gated Alpaca prompt pilot; never publish or save a result."""
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
ROOT = Path("/var/lib/gaemigtp-news/alpaca-private")
sys.path.insert(0, str(APP))

def candidates(tax, article):
    body = " ".join(str(article.get(k) or "") for k in ("headline", "summary", "body")).casefold()
    ranked = []
    for theme in tax["themes"]:
        score = 0
        for term in [theme["label"], *theme.get("aliases", []), theme["id"].replace("_", " ")]:
            term = term.casefold().strip()
            if len(term) < 3:
                continue
            if term.isascii():
                match = re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", body)
            else:
                match = term in body
            if match:
                score = max(score, len(term))
        if score:
            ranked.append((score, theme))
    ranked.sort(key=lambda x: (-x[0], x[1]["id"]))
    return [x[1] for x in ranked[:12]]

def addendum(tax, shortlist):
    # Existing prompt/title/lines/keyword/category requirements remain verbatim.
    return (
        "\n기존 JSON 항목마다 related_sectors(산업명 배열), related_themes(테마명 배열), "
        "candidate_themes(사전에 없는 새 테마명 배열)를 추가한다. "
        "기사의 실제 사업·수요·공급·정책과 직접 연결되는 것만 선택하고, 단순 기업명 언급이나 주가 추측은 제외한다. "
        "근거가 없으면 빈 배열. 새로운 테마는 후보에만 넣는다. 기존 제목·본문·키워드·발행 판단 규칙은 그대로 유지한다. "
        "산업명 후보=" + "|".join(s["label"] for s in tax["sectors"]) +
        "\n관련 테마 후보=" + "|".join(t["label"] for t in shortlist) +
        "\n후보에 없더라도 기사에 직접 근거가 있는 구체적 테마는 정확한 이름을 제안할 수 있다."
    )

def normalize(tax, row):
    sector_index = {s["label"]: s for s in tax["sectors"]}
    terms = {}
    for t in tax["themes"]:
        for name in [t["id"], t["label"], *t.get("aliases", [])]:
            terms.setdefault(name.strip().casefold(), set()).add(t["id"])
    known_themes, pending, known_sectors = [], [], []
    def names(key):
        values = row.get(key)
        return [v.strip() for v in values if isinstance(v, str) and v.strip()][:8] if isinstance(values,list) else []
    for label in names("related_sectors"):
        if label in sector_index and sector_index[label]["id"] not in known_sectors:
            known_sectors.append(sector_index[label]["id"])
    for label in names("related_themes") + names("candidate_themes"):
        matches = terms.get(label.casefold(), set())
        if len(matches) == 1:
            ident = next(iter(matches))
            if ident not in known_themes: known_themes.append(ident)
        elif label not in pending:
            pending.append(label)
    return {"sector_ids":known_sectors,"theme_ids":known_themes,"pending_theme_names":pending}

def main():
    from backend import us_alpaca_private as job
    tax = json.loads((APP / "backend/data/sector_theme.json").read_text(encoding="utf-8"))
    assert len(tax["sectors"]) == 34 and len(tax["themes"]) == 359
    key = job.first("GROQ_API_KEY")
    if not key:
        print("PILOT_SKIPPED=missing_model_credentials")
        return
    now=time.time()
    db_path=ROOT/"pilot.sqlite3"
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        total,count,last,minute=db.execute(
            f"SELECT coalesce(sum({job.CHARGED_TOKENS}),0),count(*),coalesce(max(at),0),"
            f"coalesce(sum(CASE WHEN at>? THEN ({job.CHARGED_TOKENS}) ELSE 0 END),0) FROM usage WHERE at>?",
            (now-60,now-job.DAY)).fetchone()
        pause=db.execute("SELECT value FROM control WHERE key='pause'").fetchone()
        if (pause and pause[0]>now) or count>=job.DAILY_REQUESTS-2 or total>job.DAILY_TOKENS-2*job.MINUTE_TOKENS or last>now-60 or minute>0:
            print("PILOT_SKIPPED=existing_news_budget_guard")
            return
        rows=db.execute("SELECT input,result FROM news WHERE status='private_ready' AND created>? ORDER BY created DESC LIMIT 80",(now-job.DAY,)).fetchall()
        profiles={**job.cached_profiles(db), **job.shared_profiles(db_path)}
        chosen=None
        for raw, saved in rows:
            inp=json.loads(raw); original=json.loads(saved)
            shortlist=candidates(tax,inp)
            if not shortlist:continue
            syms=inp.get("tickers") or [inp["ticker"]]
            inp.update(id=1,company_profiles={s:profiles[s] for s in syms if s in profiles},
                missing_profiles=[s for s in syms if s not in profiles],
                company_names={s:inp["name"] if s==inp["ticker"] else s for s in syms})
            content=job.PROMPT+addendum(tax,shortlist)
            payload={"model":job.MODEL,"messages":[{"role":"system","content":content},{"role":"user","content":json.dumps([inp],ensure_ascii=False)}],"max_completion_tokens":job.MAX_OUTPUT,"temperature":0.2,"reasoning_effort":"none","response_format":{"type":"json_object"},"stream":False}
            data=json.dumps(payload,ensure_ascii=False).encode()
            reservation=len(data)+job.MAX_OUTPUT+256
            if reservation <= job.MINUTE_TOKENS:
                chosen=(data,reservation,original,shortlist)
                break
    if not chosen:
        print("PILOT_SKIPPED=no_article_within_existing_token_budget")
        return
    data,reservation,original,shortlist=chosen
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=data,headers={"Authorization":"Bearer "+key.strip(),"Content-Type":"application/json","User-Agent":job.UA},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=30) as resp: reply=json.load(resp)
    except urllib.error.HTTPError as exc:
        print("PILOT_SKIPPED=provider_http_"+str(exc.code));return
    choice=reply["choices"][0]
    if choice.get("finish_reason")=="length":
        print("PILOT_SKIPPED=provider_output_truncated");return
    result=json.loads(choice["message"]["content"])["items"]
    assert len(result)==1 and result[0]["id"]==1
    row=result[0]; normalized=normalize(tax,row)
    # Report only generated metadata and public-news title; do not log raw source body or secrets.
    report={"model":job.MODEL,"input_news_title":original.get("title"),"pilot_title":row.get("title"),
        "original_keyword":original.get("keyword"),"pilot_keyword":row.get("keyword"),
        "old_publish":original.get("publish"),"new_publish":row.get("publish"),
        "old_category":original.get("category"),"new_category":row.get("category"),
        "two_lines":isinstance(row.get("lines"),list) and len(row["lines"])==2,
        "three_new_arrays":all(isinstance(row.get(k),list) for k in ("related_sectors","related_themes","candidate_themes")),
        "shortlist":[t["label"] for t in shortlist],**normalized,
        "provider_usage":reply.get("usage",{}),"conservative_reservation":reservation,
        "production_code_or_news_changed":False,"provider_calls":1}
    print("ALPACA_SECTOR_THEME_PILOT="+json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
