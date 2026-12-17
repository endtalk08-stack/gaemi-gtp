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

def compact_addendum(tax, shortlist):
    return ("\n기존 규칙과 JSON 필드는 그대로 유지. 각 항목에 related_sectors(산업명 배열), "
            "related_themes(테마명 배열), candidate_themes(새 테마 후보 배열) 추가. "
            "기사에 직접 근거 있는 것만 선택, 근거 없으면 []. "
            "산업="+"|".join(s["label"] for s in tax["sectors"])+
            "\n테마 후보="+"|".join(t["label"] for t in shortlist)+
            "\n새 테마는 candidate_themes에 제안.")

def main():
    from backend import us_alpaca_private as job
    tax=json.loads((APP/"backend/data/sector_theme.json").read_text(encoding="utf-8"))
    now=time.time()
    db_path=ROOT/"pilot.sqlite3"
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        rows=db.execute("SELECT status,input,result FROM news WHERE status IN ('private_ready','queued') AND created>? ORDER BY created DESC",(now-job.DAY,)).fetchall()
        profiles={**job.cached_profiles(db),**job.shared_profiles(db_path)}
        try:names=job.ranking()
        except Exception:names={}
        report={}
        examples=[]
        for status,raw,saved in rows:
            inp=json.loads(raw)
            syms=inp.get("tickers") or [inp["ticker"]]
            inp.update(id=1,company_profiles={s:profiles[s] for s in syms if s in profiles},
                missing_profiles=[s for s in syms if s not in profiles],
                company_names={s:names.get(s,inp["name"] if s==inp["ticker"] else s) for s in syms})
            shortlist=candidates(tax,inp)
            def reserved(prompt):
                payload={"model":job.MODEL,"messages":[{"role":"system","content":prompt},{"role":"user","content":json.dumps([inp],ensure_ascii=False)}],"max_completion_tokens":job.MAX_OUTPUT,"temperature":0.2,"reasoning_effort":"none","response_format":{"type":"json_object"},"stream":False}
                return len(json.dumps(payload,ensure_ascii=False).encode())+job.MAX_OUTPUT+256
            a,b,c=map(reserved,(job.PROMPT,job.PROMPT+addendum(tax,shortlist),job.PROMPT+compact_addendum(tax,shortlist)))
            bucket=report.setdefault(status,{"articles":0,"original_fits":0,"extended_fits":0,"compact_fits":0,"would_block_original":0,"would_block_compact":0,"candidate_match":0,"max_original":0,"max_extended":0,"max_compact":0})
            bucket["articles"]+=1
            bucket["original_fits"]+=int(a<=job.MINUTE_TOKENS)
            bucket["extended_fits"]+=int(b<=job.MINUTE_TOKENS)
            bucket["compact_fits"]+=int(c<=job.MINUTE_TOKENS)
            bucket["would_block_original"]+=int(a<=job.MINUTE_TOKENS<b)
            bucket["would_block_compact"]+=int(a<=job.MINUTE_TOKENS<c)
            bucket["candidate_match"]+=bool(shortlist)
            for key,val in (("max_original",a),("max_extended",b),("max_compact",c)):
                bucket[key]=max(bucket[key],val)
            if saved and shortlist and len(examples)<8:
                original=json.loads(saved)
                examples.append({"title":original.get("title"),"keyword":original.get("keyword"),"candidate_labels":[t["label"] for t in shortlist],"original_reservation":a,"full_addendum_reservation":b,"compact_reservation":c})
    check=normalize(tax,{"related_sectors":["자동차·모빌리티","허위섹터"],"related_themes":["자율주행","자율주행"],"candidate_themes":["새로운 독립 테마"]})
    assert check=={"sector_ids":["automotive"],"theme_ids":["autonomous"],"pending_theme_names":["새로운 독립 테마"]}
    print("ALPACA_TAXONOMY_DRY_RUN="+json.dumps({"model":job.MODEL,"minute_budget":job.MINUTE_TOKENS,"counts":report,"examples":examples,"normalization_test":check,"existing_prompt_unchanged":True,"provider_calls":0,"production_news_written":False},ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
