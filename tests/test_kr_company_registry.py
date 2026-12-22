import copy
import datetime as dt
import unittest
from backend.kr_company_registry import KST, parse_listing, candidates, register, validate, upload_registry, REGISTRY_KEY

TX = {"version":"test","sectors":[{"id":"aerospace","label":"우주·항공","theme_ids":["satellite"]}],
      "themes":[{"id":"satellite","label":"인공위성"}]}
TABLE = '<table><tr>'+''.join('<th>'+v+'</th>' for v in ['회사명','시장구분','종목코드','업종','주요제품','상장일'])+'</tr>' + ''.join(
    '<tr>'+''.join('<td>'+c+'</td>' for c in r)+'</tr>' for r in [
      ['컨텍','코스닥','451760','컴퓨터 프로그래밍','위성 데이터 수신','2023-11-09'],
      ['AP위성','코스닥','211270','통신기기 제조업','위성통신 단말기','2016-03-04'],
      ['중복','코스닥','111111','업종','제품','2020-01-01'],
      ['중복','유가','222222','업종','제품','2020-01-01']])+'</table>'
NOW = dt.datetime(2026,12,22,14,31,tzinfo=KST)
RANK = {"ok":True,"market":"kr","rank_as_of":NOW.isoformat(),"items":[{"name":n} for n in ["컨텍","AP위성","중복","삼성전자우"]]}
GOOD = {"items":[{"ticker":"211270","name":"AP위성","intro":"위성통신 단말기를 제조하는 기업이다.","sector_id":"aerospace","theme_ids":["satellite"]}]}

class RegistryTests(unittest.TestCase):
    def test_listing_identity(self):
        rows=parse_listing(TABLE)
        self.assertEqual(set(rows),{"컨텍","AP위성"})
        self.assertEqual(rows["AP위성"]["ticker"],"211270")
        self.assertEqual(len(candidates([x["name"] for x in RANK["items"]],rows,{"451760"},{},NOW.date().isoformat())),1)
        with self.assertRaises(ValueError):
            parse_listing("<table><tr><td>wrong format</td></tr></table>")

    def test_register_once_before_model_call(self):
        rows=parse_listing(TABLE)
        state={}
        saves=[]
        calls=[]
        def model(items, tx):
            calls.append(items)
            self.assertEqual(saves[-1]["attempted"]["211270"],"2026-12-22")
            return GOOD,99
        save=lambda obj:saves.append(copy.deepcopy(obj))
        first=register(RANK,rows,TX,{"451760"},state,NOW,model,save)
        self.assertEqual(first["registered"],1)
        second=register(RANK,rows,TX,{"451760"},state,NOW,model,save)
        self.assertEqual(second["status"],"nothing_new")
        self.assertEqual(len(calls),1)
        self.assertEqual(state["items"]["211270"]["theme_labels"],["인공위성"])

    def test_invalid_model_never_copies_guesses(self):
        rows=[parse_listing(TABLE)["AP위성"]]
        for change in [{"ticker":"111111"},{"name":"삼성전자"},{"sector_id":"fake"},{"theme_ids":["invalid"]}]:
            bad={"items":[{**GOOD["items"][0],**change}]}
            self.assertEqual(validate(bad,rows,TX,NOW),{})
    
    def test_intro_does_not_repeat_exact_company_name(self):
        rows=[parse_listing(TABLE)['AP위성']]
        result={'items':[{**GOOD['items'][0],'intro':'AP위성은 위성통신 단말기를 제조하는 기업이다.'}]}
        self.assertEqual(validate(result, rows, TX, NOW)['211270']['intro'],'위성통신 단말기를 제조하는 기업이다.')

    def test_failure_has_no_retry_storm(self):
        rows=parse_listing(TABLE)
        state={}
        def fail(*args):
            raise RuntimeError("groq_http_429")
        with self.assertRaises(RuntimeError):
            register(RANK,rows,TX,{"451760"},state,NOW,fail,lambda x:None)
        self.assertEqual(register(RANK,rows,TX,{"451760"},state,NOW,fail,lambda x:None)["status"],"nothing_new")
        self.assertEqual(state["requests"],1)
    
    def test_stale_rank_and_daily_cap(self):
        rows=parse_listing(TABLE)
        state={"quota_day":"2026-12-22","requests":2}
        never=lambda *args:self.fail("unexpected model")
        self.assertEqual(register(RANK,rows,TX,{"451760"},state,NOW,never,lambda x:None)["status"],"daily_cap")
        self.assertEqual(register(RANK,rows,TX,{"451760"},state,NOW+dt.timedelta(minutes=4),never,lambda x:None)["status"],"rank_stale")

    def test_fixed_private_registry_storage(self):
        import hashlib, hmac, json
        from types import SimpleNamespace
        from unittest.mock import patch
        uploader=SimpleNamespace(ACCOUNT_ID="a"*32, BUCKET="gaemigtp-news-data",
            _sign=lambda key, data:hmac.new(key,data.encode(),hashlib.sha256).digest())
        body={"ok":True,"items":{},"requests":1}
        calls=[]
        def put(url, **kwargs):
            calls.append(url)
            self.assertEqual(url, "https://"+"a"*32+".r2.cloudflarestorage.com/gaemigtp-news-data/"+REGISTRY_KEY)
            self.assertEqual(json.loads(kwargs["data"]),body)
            self.assertFalse(kwargs["allow_redirects"])
            return SimpleNamespace(status_code=200)
        with patch.dict("os.environ",{"R2_ACCESS_KEY_ID":"fake","R2_SECRET_ACCESS_KEY":"fake"}):
            upload_registry(body,uploader,put)
            with self.assertRaises(ValueError): upload_registry(body,SimpleNamespace(ACCOUNT_ID="a"*32,BUCKET="wrong"),put)
        self.assertEqual(len(calls),1)

if __name__=="__main__":
    unittest.main()
