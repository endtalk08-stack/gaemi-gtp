import datetime as dt
import unittest
from unittest.mock import Mock
from kr_popular_ai_preview import KST, collect_existing, rank10, run, sources, validate

NOW = dt.datetime(2026, 12, 21, 12, 30, tzinfo=KST)
NAMES = ["검증전자","검증바이오","검증소재","KODEX 검증","검증시스템","다른기업","검증유통","검증해운","검증제약","검증정밀"]
def board():
    return {"ok":True,"market":"kr","rank_as_of":NOW.isoformat(),"items":[
        {"rank":i,"name":name,"change_pct":-1.3 if i==2 else 0 if i==5 else 1.2}
        for i,name in enumerate(NAMES,1)]}

def article(title,n=1,url=None):
    return {"title":title,"description":"기사에서 발표 시점을 설명했다.",
            "pubDate":(NOW-dt.timedelta(minutes=n)).isoformat(),"url":url or f"https://example.com/{n}"}

class Pilot(unittest.TestCase):
    def test_uses_exact_existing_stock_collector_arguments(self):
        fetch=Mock(return_value=[{"title":"source"}])
        normalise=Mock(return_value={"title":"clean"})
        merge=Mock(return_value=[{"title":"collect"}])
        self.assertEqual(collect_existing("검증전자",NOW,fetch,normalise,merge),[{"title":"collect"}])
        fetch.assert_called_once_with("검증전자",market="한국",limit=50,raise_on_error=True)
        merge.assert_called_once_with([], [{"title":"clean"}], NOW)

    def test_no_extra_title_event_or_eight_am_filter(self):
        rows=[article("장 전 공개된 이야기",333), article("전날 늦은 시간 보도",860),
              article("제목에 종목 식별어 없음",3),article("다른 제목 같은 링크",4,"https://example.com/3"),
              article("오래된 보도",1441)]
        report=sources(rows,NOW)
        self.assertEqual([a["title"] for a in report],
                         ["제목에 종목 식별어 없음","장 전 공개된 이야기","전날 늦은 시간 보도"])

    def test_newest_five_limit(self):
        self.assertEqual([r["title"] for r in sources([article(str(i),i) for i in range(9,0,-1)],NOW)],list("12345"))

    def test_rank_freshness(self):
        with self.assertRaises(ValueError):
            rank10(board(),NOW+dt.timedelta(minutes=5))

    def test_two_directions_only_and_wait(self):
        ai=Mock(return_value=({"kind":"skip"}, {"model":"openai/gpt-oss-120b"}))
        wait=Mock()
        data=run(board(),NOW,lambda r:[article(r["name"]+" 관련 기사")],ai,wait=wait)
        self.assertEqual([c.args[0]["direction"] for c in ai.call_args_list],["상승","하락"])
        self.assertEqual([r["status"] for r in data["rows"][:2]],["model_skip","model_skip"])
        self.assertEqual(data["rows"][0]["model_decision"],"skip")
        self.assertFalse(any("preview" in r for r in data["rows"]))
        wait.assert_called_once_with(300)

    def test_quote_and_direction_validation_not_word_list(self):
        a=sources([article("검증전자 거래소 조사 발표")],NOW)
        payload={"kind":"why","headline_keyword":"거래소 조사","lines":["검증전자는 거래소 조사 발표 소식에 하락했다.","거래소는 이날 조사를 발표했다."],"source_id":1,"evidence":a[0]["title"]}
        stock={"name":"검증전자","direction":"하락"}
        self.assertEqual(validate(payload,stock,a)[0],"why")
        self.assertEqual(validate({**payload,"evidence":"원문에 없는 사실"},stock,a)[0],"ungrounded_quote")
        self.assertEqual(validate(payload,{**stock,"direction":"상승"},a)[0],"wrong_direction")
        self.assertEqual(validate({**payload,"kind":"issue"},stock,a)[0],"bad_shape")
