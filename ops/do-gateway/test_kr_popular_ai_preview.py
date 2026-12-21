import datetime as dt
import unittest
from unittest.mock import Mock
from kr_popular_ai_preview import KST, rank10, run, sources, validate

NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=KST)
NAMES = ["검증전자","검증바이오","검증소재","KODEX 검증","검증시스템","다른기업","검증유통","검증해운","검증제약","검증정밀"]
def board():
    return {"ok":True, "market":"kr", "rank_as_of":NOW.isoformat(), "items":[
        {"rank":i,"name":name,"change_pct":-1.3 if i == 2 else 0 if i == 5 else 1.2}
        for i,name in enumerate(NAMES,1)]}

def article(name, content, n=1):
    return {"title":name+" "+content,"description":"이번 계약 기간은 2년이다.",
        "pubDate":(NOW - dt.timedelta(minutes=n)).isoformat(),"originallink":f"https://news.example/{n}"}

class Pilot(unittest.TestCase):
    def test_rank_only_fresh_domestic_top10(self):
        d=board(); self.assertEqual(len(rank10(d,NOW)[1]),10)
        with self.assertRaises(ValueError): rank10(d,NOW+dt.timedelta(minutes=6))
        for changes in (dict(market="us"),dict(items=d["items"][:9])):
            with self.assertRaises(ValueError): rank10({**d,**changes},NOW)
    def test_filters_newest_five_and_excludes_wrong_company(self):
        found=sources("검증전자", [article("검증전자","계약 소식에 상승",n) for n in range(1,9)]
          + [article("검증전자우","납품 계획",70),article("검증전자","공급계약 체결",1)], NOW)
        self.assertEqual(len(found),1)  # same headline and duplicate source URL
        distinct=[article("검증전자",f"계약 {i}호 소식에 상승",i) for i in range(1,9)]
        self.assertEqual([r["id"] for r in sources("검증전자",distinct,NOW)],list(range(1,6)))
    def test_no_issue_fallback_or_unattributed_reason(self):
        stock=rank10(board(),NOW)[1][0]
        a=sources(stock["name"],[article(stock["name"],"공급계약 체결")],NOW)
        mock={"kind":"why","source_id":1,"headline_keyword":"공급 계약","lines":["검증전자가 공급계약 소식으로 상승했다.","계약 기간은 2년이다."],"evidence":"공급계약 체결"}
        self.assertEqual(validate(mock,stock,a),("no_direct_cause",None))
        self.assertEqual(validate({**mock,"kind":"issue"},stock,a),("bad_shape",None))
        self.assertEqual(validate({**mock,"evidence":"원문에 없는 내용"},stock,a),("ungrounded_quote",None))
    def test_two_directions_only_with_five_minute_spacing(self):
        def gather(stock):
            n=stock["name"]
            reason={"검증전자":"공급계약 소식에 상승","검증바이오":"임상 지연 소식에 하락","검증소재":"계약 소식에 상승"}.get(n)
            return [article(n,reason)] if reason else []
        def model(stock,articles):
            name=stock["name"]; direction=stock["direction"]
            return {"kind":"why","source_id":1,"headline_keyword":"공급 계약" if direction=="상승" else "임상 지연",
                "evidence":articles[0]["title"],"lines":[f"{name}는 보도된 소식에 {direction}했다.","기사에 발표 일정이 담겼다."]},{}
        ai, pause = Mock(side_effect=model), Mock()
        data=run(board(),NOW,gather,ai,wait=pause)
        labels=[r["preview"]["label"] for r in data["rows"] if "preview" in r]
        self.assertEqual(labels,["왜 올랐을까?","왜 하락했을까?"]); self.assertEqual(data["model_calls"],2)
        self.assertEqual(data["rows"][3]["status"],"etf_not_in_pilot")
        self.assertEqual(data["rows"][4]["status"],"flat")
        pause.assert_called_once_with(300)
    def test_live_review_can_verify_model_abstains_instead_of_creating_an_issue(self):
        ai=Mock(return_value=({"kind":"skip","headline_keyword":"","lines":[],"source_id":0,"evidence":""},{}))
        data=run(board(),NOW,lambda r:[article(r["name"],"오늘 공급계약 체결")],
                 ai, wait=Mock(), review_uncertain=True)
        self.assertEqual(data["model_calls"],2)
        self.assertFalse(any("preview" in r for r in data["rows"]))

    def test_absent_cause_does_not_call_model(self):
        ai=Mock()
        data=run(board(),NOW,lambda r:[article(r["name"],"오늘 공급계약 체결")], ai)
        self.assertEqual(data["model_calls"],0);ai.assert_not_called()

if __name__ == "__main__":
    unittest.main()
