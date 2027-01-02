"""Regression for published false-flow stories, source evidence and future export."""
import datetime as dt
import json
from pathlib import Path
import tempfile

from backend import us_alpaca_private as private, us_alpaca_public_export as export, news_rules, tv_news_feed


def test_transaction_not_physical_supply():
    for headline,body in [
        ("구리 공급 부족 우려","정제동 수입 수요 증가"),
        ("원유 순유입 100만 배럴","수입량 증가"),
        ("JP모건 의결권 지분 5.05% 변동","의결권 공시"),
        ("Tesla plans to buy shares","future proposal"),
        ("기업 자사주 매입 발표","자사주 매입 계획"),
        ("시스코 보안업체 인수","다른 기관이 주식을 매수했다"),
    ]:
        assert not export.financial_flow(headline,body),headline
    for headline,body in [
        ("ARK 인베스트, 팔란티어 지분 축소","총 6,739주를 매도했다"),
        ("ARK Invest trims Palantir stake","ARK sold 6,739 shares"),
        ("비트코인 ETF 1억 달러 순유출","현물 ETF에서 순유출 확인"),
        ("기관 순매수 확대",""),
        ("엔비디아 공매도 잔고 증가",""),
        ("Investors sold 6700 shares",""),
    ]:
        assert export.financial_flow(headline,body),headline


def test_public_export_reclassifies_legacy_without_mutating_private_records():
    dbpath=Path(tempfile.mkdtemp())/"pilot.sqlite3"
    now=dt.datetime.now(dt.timezone.utc)
    db=private.connect_db(dbpath)
    def put(id,cat,heading,source_title,body,source_body,keyword,symbol):
        raw={"headline":source_title,"body":source_body,"tickers":[symbol],"scope":"turnover_top100"}
        out={"publish":True,"title":heading,"lines":[body],"category":cat,"keyword":keyword}
        db.execute("INSERT INTO news(id,fingerprint,source_url,created,ticker,title,status,input,result) VALUES(?,?,?,?,?,?,?,?,?)",
            (id,id,"https://example.test/"+id,now.timestamp()-5,symbol,source_title,"private_ready",json.dumps(raw),json.dumps(out)))
    put("copper","수급","미 정부, 정제동 수입 관세 15% 부과","Trump imposes 15% tariff on refined copper imports","미국 대통령이 정제동 수입 관세를 부과한다고 발표했다.","The U.S. imposes a tariff.","정제동 수입 관세 15%","FCX")
    put("voting","수급","제이피모간, AIXTRON 지분 4.99%로 확대","JPMorgan voting rights disclosure","의결권 보유 현황 변경을 공시했다.","Voting rights changed; no trading data.","의결권 4.99% 공시","JPM")
    put("actual","경영","ARK 인베스트, 팔란티어 지분 축소","ARK Invest trims Palantir stake","총 6,739주를 매도했다.","ARK sold 6,739 shares.","팔란티어 지분 축소","PLTR")
    put("unclear","수급","구리 공급 부족 전망","Copper supply outlook","구리 수입 물량이 증가할 전망이다.","Copper import volumes may grow.","구리 공급 부족 전망","FCX")
    put("cisco","인수합병","시스코, 보안업체 인수","Cisco buys cybersecurity company","시스코가 보안업체를 인수했다.","Cisco acquires a company.","보안업체 인수","CSCO")
    db.commit()
    before=list(db.execute("SELECT id,result,status FROM news"))
    items={item["title"]:item for item in export.build_feed(dbpath,now)["items"]}
    assert len(items)==5
    assert items["미 정부, 정제동 수입 관세 15% 부과"]["category"]=="원자재"
    assert items["미 정부, 정제동 수입 관세 15% 부과"]["tickers"]==[]
    assert items["미 정부, 정제동 수입 관세 15% 부과"]["main_category"]=="종목"
    assert items["구리 공급 부족 전망"]["category"]=="원자재"
    assert items["제이피모간, AIXTRON 지분 4.99%로 확대"]["category"]=="경영"
    assert items["ARK 인베스트, 팔란티어 지분 축소"]["category"]=="수급"
    assert items["시스코, 보안업체 인수"]["category"]=="인수합병"
    assert before==list(db.execute("SELECT id,result,status FROM news"))
    db.close()


def test_headline_collectors_do_not_use_ownership_as_flow():
    assert news_rules.classify("Nvidia insider sells 6,000 shares")["category"]=="수급"
    assert news_rules.classify("Nvidia insider holdings disclosure")["category"]!="수급"
    assert tv_news_feed.category_of({"categories":["stock"],"title_ko":"기관, 엔비디아 주식 6,000주 매도"})=="수급"
    assert tv_news_feed.category_of({"categories":["stock"],"title_ko":"JP모건 의결권 지분 변동"})!="수급"
