import unittest, time, json
from backend import us_reuters_weekend as r
from backend import us_alpaca_private as p

class ReutersTaxonomyTest(unittest.TestCase):
    def test_reuters_registered_theme_backfills_missing_sector_at_export(self):
        db=p.connect_db(":memory:");now=time.time()
        x={"publish":True,"main_category":"시장","category":"정책",
           "title":"공급 부족 심화에 상하이 구리 1% 이상 상승",
           "keyword":"구리 공급 부족","markets":[],"lines":["구리 공급이 부족했다."]}
        db.execute("INSERT INTO news(id,created,status,input,result,analyzed_at) VALUES(?,?,?,?,?,?)",
                   ("copper",now,"private_ready",json.dumps({"tickers":[]}),json.dumps(x),now))
        item=r.feed(db,now)["items"][0]
        self.assertEqual(item["related_sectors"],["철강·금속·광물"])
        self.assertEqual(item["related_themes"],["구리"])
        self.assertEqual(item["related_sector_ids"],["metals"])
        self.assertEqual(item["related_theme_ids"],["copper"])
        self.assertEqual(item["title"],x["title"])
        self.assertEqual(item["keyword"],x["keyword"])
        self.assertEqual(item["category"],x["category"])
        self.assertEqual(item["tickers"],[])
        self.assertEqual(json.loads(db.execute("SELECT result FROM news").fetchone()[0]),x)

    def test_reuters_theme_fallback_preserves_ai_and_ignores_incidental_words(self):
        taxonomy,_=p.taxonomy_prompt()
        self.assertTrue(taxonomy)
        self.assertEqual(r.reuters_taxonomy({"title":"유로 및 엔화 환율 전망","keyword":"구리","lines":["구리"]},taxonomy),{})
        self.assertEqual(r.reuters_taxonomy({"title":"구리시 정책 발표"},taxonomy),{})
        self.assertEqual(r.reuters_taxonomy({"title":"구리와 로보택시 전망"},taxonomy),{})
        tags=r.reuters_taxonomy({"title":"트럼프, 중국 AI 칩 법안 발효"},taxonomy)
        self.assertEqual(tags["related_sectors"],["반도체"])
        self.assertEqual(tags["related_themes"],["AI 가속기"])
        tags=r.reuters_taxonomy({"title":"SK하이닉스, HBM4E 양산 개시",
          "related_sector_ids":["semiconductor"],"related_sectors":["반도체"],
          "taxonomy_version":taxonomy["version"]},taxonomy)
        self.assertEqual(tags["related_themes"],["HBM"])
        tags=r.reuters_taxonomy({"title":"시장 전망","related_theme_ids":["copper"],
          "related_themes":["구리"],"taxonomy_version":taxonomy["version"]},taxonomy)
        self.assertEqual(tags["related_sectors"],["철강·금속·광물"])
        tags=r.reuters_taxonomy({"title":"구리 가격 상승","related_sector_ids":["semiconductor"],
          "related_sectors":["반도체"],"related_theme_ids":["hbm"],"related_themes":["HBM"],
          "taxonomy_version":taxonomy["version"]},taxonomy)
        self.assertEqual(tags["related_theme_ids"],["hbm"])
        self.assertEqual(tags["related_sector_ids"],["semiconductor"])

if __name__ == '__main__':
    unittest.main()
