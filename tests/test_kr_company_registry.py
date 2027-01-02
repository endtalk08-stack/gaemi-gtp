import copy
import datetime as dt
import unittest
from backend.kr_company_registry import KST, parse_listing, master_index, build_registry, rank_names, upload_registry, REGISTRY_KEY

TX={"version":"test","sectors":[{"id":"comm","label":"커뮤니케이션"}],
    "themes":[{"id":"telecom","label":"특수 통신","primary_sector_id":"comm"}]}
MASTER={"schema_version":1,"taxonomy_version":"registered","groups":[{"sector":"커뮤니케이션","industry":"특수 통신","KR":["211270"],"US":[]}]}
TABLE='<table><tr>'+''.join('<th>'+v+'</th>' for v in ['회사명','시장구분','종목코드','업종','주요제품','상장일'])+'</tr>'+''.join(
    '<tr>'+''.join('<td>'+c+'</td>' for c in r)+'</tr>' for r in [
      ['컨텍','코스닥','451760','컴퓨터 프로그래밍','위성 데이터 수신','2023-11-09'],
      ['AP위성','코스닥','211270','통신기기 제조업','위성통신 단말기','2016-03-04'],
      ['중복','코스닥','111111','업종','제품','2020-01-01'],
      ['중복','유가','222222','업종','제품','2020-01-01']])+'</table>'
NOW=dt.datetime(2026,12,22,14,31,tzinfo=KST)
RANK={"ok":True,"market":"kr","rank_as_of":NOW.isoformat(),"items":[{"name":n} for n in ["컨텍","AP위성","중복","삼성전자우"]]}

class RegistryTests(unittest.TestCase):
    def test_listing_identity(self):
        rows=parse_listing(TABLE)
        self.assertEqual(set(rows),{"컨텍","AP위성"})
        self.assertEqual(rows["AP위성"]["ticker"],"211270")
        with self.assertRaises(ValueError):parse_listing("<table><tr><td>wrong format</td></tr></table>")

    def test_exact_registered_code_only(self):
        rows=parse_listing(TABLE)
        result=build_registry(rows,MASTER,TX,NOW)
        self.assertEqual(set(result["items"]),{"211270"})
        self.assertEqual(result["items"]["211270"]["sector_label"],"커뮤니케이션")
        self.assertEqual(result["items"]["211270"]["theme_labels"],["특수 통신"])
        self.assertEqual(result["items"]["211270"]["intro"],"주요 사업 및 제품: 위성통신 단말기.")
        self.assertEqual(result["master_version"],"registered")
        self.assertEqual(result["schema_version"],2)

    def test_legacy_intro_preserved_but_ai_labels_replaced(self):
        old={"items":{"211270":{"ticker":"211270","name":"AP위성","intro":"위성통신 단말기를 제조하는 기업이다.","sector_label":"틀린 이름","theme_labels":["틀린 분류"]}}}
        result=build_registry(parse_listing(TABLE),MASTER,TX,NOW,legacy=old)
        item=result["items"]["211270"]
        self.assertEqual(item["intro"],old["items"]["211270"]["intro"])
        self.assertEqual(item["theme_labels"],["특수 통신"])
        self.assertEqual(old["items"]["211270"]["theme_labels"],["틀린 분류"])
        again=build_registry(parse_listing(TABLE),MASTER,TX,NOW,current=result,names=["컨텍"])
        self.assertEqual(result,again)

    def test_bad_master_never_guesses(self):
        for bad in ({**MASTER,"groups":[{**MASTER["groups"][0],"sector":"unknown"}]},
                    {**MASTER,"groups":[{**MASTER["groups"][0],"KR":["211270","211270"]}]}):
            with self.assertRaises(ValueError):master_index(bad,TX)

    def test_stale_rank(self):
        self.assertEqual(rank_names(RANK,NOW),["컨텍","AP위성","중복","삼성전자우"])
        self.assertEqual(rank_names(RANK,NOW+dt.timedelta(minutes=4)),[])

    def test_fixed_private_registry_storage(self):
        import hashlib,hmac,json
        from types import SimpleNamespace
        from unittest.mock import patch
        uploader=SimpleNamespace(ACCOUNT_ID="a"*32,BUCKET="gaemigtp-news-data",
             _sign=lambda key,data:hmac.new(key,data.encode(),hashlib.sha256).digest())
        body={"ok":True,"items":{},"schema_version":2}
        calls=[]
        def put(url,**kwargs):
            calls.append(url)
            self.assertEqual(url,"https://"+"a"*32+".r2.cloudflarestorage.com/gaemigtp-news-data/"+REGISTRY_KEY)
            self.assertEqual(json.loads(kwargs["data"]),body)
            self.assertFalse(kwargs["allow_redirects"])
            return SimpleNamespace(status_code=200)
        with patch.dict("os.environ",{"R2_ACCESS_KEY_ID":"fake","R2_SECRET_ACCESS_KEY":"fake"}):
            upload_registry(body,uploader,put)
            with self.assertRaises(ValueError):upload_registry(body,SimpleNamespace(ACCOUNT_ID="a"*32,BUCKET="wrong"),put)
        self.assertEqual(len(calls),1)

if __name__=="__main__": unittest.main()
