"""One private, non-publishing market-close check with the three original cited stories."""
import datetime as dt
import json
import sys
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend import us_market_ai as market
from backend.us_news_shared import read_r2_json

KEY="private/broadcast-popular/us-market-free-rules-20261230.json"
def main():
    kr.storage_environment()
    report={"mode":"private_market_free_rules","asset":"nasdaq","completed":False}
    def done(status,**fields):
        report.update(status=status,completed=True,**fields)
        kr.private_upload(report,KEY)
        print("MARKET_FREE_RULES="+json.dumps({"status":status,"line_count":len(report.get("answer",{}).get("lines",[])),"tokens":report.get("tokens"),"sources":len(report.get("sources",[]))},ensure_ascii=False),flush=True)
    assert "문장 수 제한 없이" in market.US_FREE_PROMPT
    assert not any(x in market.US_FREE_PROMPT for x in ("원인은 한 단계만","lines[0]","lines[1]","한 가지만"))
    current=read_r2_json(market.MARKET_KEY)
    row=next((r for r in current.get("items",[]) if r.get("asset")=="nasdaq"),None)
    if not row:return done("no_previous_article")
    if not str(row.get("generated_at","")).startswith("2026-12-29T22:10"):return done("different_session")
    sources=row.get("sources") or [];urls={s.get("url") for s in sources}
    if len(urls)!=3:return done("not_three_original_sources")
    stored=[x for x in market.read_stored_market_news("nasdaq") if x.get("url") in urls]
    now=dt.datetime.fromisoformat(row["generated_at"])
    heads,stats=market.collect_naver("nasdaq",now,fetch=lambda _:stored,limit=3)
    report["sources"]=[{"title":h["title"],"url":h["url"],"body_chars":len(h.get("body") or ""),"published_at":h["_published"].isoformat()} for h in heads]
    if len(heads)!=3 or not any(len(h.get("body") or "")>=300 for h in heads):return done("missing_sources_or_body")
    quote={"change_pct":row["change_pct"],"change":row["change"]}
    msg=market.build_user_message("nasdaq",{"nasdaq":quote},heads)
    try:
        ans,tokens=market.call_groq(msg,system_prompt=market.US_FREE_PROMPT)
        valid=market.validate(ans,len(heads),free_lines=True)
        if not market.polite(ans):valid.append("tone")
        if market.percent_off("nasdaq",quote,ans):valid.append("number")
        done("ok" if not valid and ans.get("keywords") else "invalid",answer=ans,tokens=tokens,validation=valid,original_line_count=len(row.get("lines") or []))
    except Exception as e:
        done("error",error=type(e).__name__+":"+str(e)[:120])
if __name__=="__main__":main()
