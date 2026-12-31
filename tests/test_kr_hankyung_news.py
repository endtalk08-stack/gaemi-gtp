import unittest
from backend import kr_hankyung_news as h

def body(text): return text + " " + ("원문에 있는 배경과 설명이다. " * 10)
class TestPrivateHankyung(unittest.TestCase):
    def test_routes(self):
        cases=[
          ("의료 AI 관련주 강세", "정부가 의료 AI 건강보험 관련 제도 검토 중이다", ("테마","테마")),
          ("해킹 공포에 보안株 뜬다", "사이버 보안 산업 수요가 늘어난다고 분석했다", ("업종","업종")),
          ("자사주 소각도 배당세 혜택 기준에 포함", "한국 국회에서 세법 개정이 통과됐다", ("경제","세금")),
          ("IRP와 ISA 절세 제도", "국내 금융 제도를 설명했다", ("경제","세금")),
          ("원·달러 환율 전망", "한국은행과 반도체 수출 전망", ("시장","금리")),
          ("코스피 약세", "한국 주요 주가지수 동향", ("시장","지수")),
          ("오늘의 프리미엄9 콘텐츠 다이제스트", "여러 소식을 모아 안내한다", ("skip","명백한 중복·홍보")),
          ("미국 정치인 발언", "다른 국가 정치에 대한 단신", None),
        ]
        for title,detail,wanted in cases:
            self.assertEqual(h.classify(title,body(detail),domestic_scope=True),wanted,title)
    def test_unknown_not_discarded(self):
        r={"id":"hankyung:unknown:0","title":"어떤 뉴스","published":100}
        self.assertEqual(h.prepare(r,{"id":r["id"],"astDescription":body("제목만으로 분류 못하는 내용")},lambda x:x,now=101)["status"],"needs_review")
    def test_global_union_provider_filter(self):
        row={"id":"hankyung:1:0","title":"경제","published":100,"provider":{"id":"hankyung"},"relatedSymbols":[]}
        other={**row,"id":"reuters:0","provider":{"id":"reuters"}}
        def get(_,p):
            return {"items":[{**row,"relatedSymbols":[{"symbol":"KRX:005930"}]}] if p.get("market_country") else [row,other]}
        rows=h.list_candidates(get,now=101)
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]["domestic_scope"])
        self.assertEqual(rows[0]["relatedSymbols"],[{"symbol":"KRX:005930"}])
    def test_summary_validation_private_only(self):
        inp={"id":"hankyung:a:0","main_category":"경제","category":"세금","headline":"배당세 변화","body":"국회에서 개정안을 통과시켰다. 제도 시행 조건은 25%이다."}
        out={"id":inp["id"],"main_category":"경제","category":"세금","title":"배당세 기준 변경","keyword":"배당소득 분리과세 기준","body":"국회가 개정안을 통과시켰다. 시행 조건은 25%이다."}
        self.assertTrue(h.validate(inp,out))
        self.assertFalse(h.draft(inp,out)["publication_enabled"])
        self.assertFalse(h.validate(inp,{**out,"main_category":"시장"}))
        self.assertFalse(h.validate(inp,{**out,"body":"조건은 50%이다."}))
        self.assertFalse(h.validate(inp,{**out,"body":"추가 납입이 바람직하다."}))
        self.assertFalse(h.validate(inp,{**out,"keyword":"배당세"}))
    def test_no_model_when_quota_unknown(self):
        inp={"status":"queued_for_private_test"}
        self.assertEqual(h.summarize_private(inp,lambda *a: self.fail("called"),None)["status"],"quota_stop")

if __name__=="__main__":unittest.main()
