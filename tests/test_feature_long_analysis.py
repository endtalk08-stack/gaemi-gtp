import unittest
import io
import json
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from backend import kr_popular_full10_test as kr, us_popular_close as us
from backend.kr_popular_full10_test import feature_article_lines, PROMPT, SUMMARY_PROMPT, publish_intraday
from backend.us_popular_close import project, ETF_PROMPT
from datetime import datetime, timezone

class FeatureLongTest(unittest.TestCase):
    def test_long_and_citations(self):
        self.assertEqual(feature_article_lines("첫 문장(소스 1,2). 둘째 문장(5,6). 셋째 문장."),["첫 문장.","둘째 문장.","셋째 문장."])
        self.assertEqual(feature_article_lines(["한 문장."]),["한 문장."])
        self.assertEqual(feature_article_lines("skip"),[])
        self.assertNotIn("두 문장",PROMPT)
        self.assertNotIn("두 문장",ETF_PROMPT)
        self.assertNotIn("두 문장",SUMMARY_PROMPT)
        self.assertIn("문장 수를 정하지 말고",SUMMARY_PROMPT)
    def test_kr_publish_long_feature_only(self):
        saved=[]
        at="2026-12-24T19:02:00+09:00"
        row={"rank":1,"name":"테스트","direction":"상승","change_pct":12,"status":"raw_response","reply":{"headline_keyword":"수요 증가 기대감에 상승","lines":["첫 문장.","둘째 문장.","셋째 문장."]},"selected_sources":[{"url":"https://example.com/source"}]}
        report={"feature_only":True,"mode":"private_admin_popular_summary","slot":"19","completed":True,"started_at":at,"updated_at":at,"rows":[row]}
        self.assertEqual(publish_intraday(report,lambda _:None,lambda data,key:saved.append(data)),1)
        self.assertEqual(len(saved[0]["items"][0]["lines"]),3)
        self.assertEqual(saved[0]["items"][0]["change_pct"],12)

    def test_kr_publish_ordinary_summary_preserves_all_sentences(self):
        at="2026-12-24T13:02:00+09:00"
        lines=["첫 문장.", "둘째 문장.", "셋째 문장."]
        row={"rank":1,"name":"테스트","direction":"보합","status":"raw_response","reply":{"kind":"news","headline_keyword":"신규 공급계약 발표","lines":lines},"selected_sources":[{"url":"https://example.com/source"}]}
        report={"mode":"private_admin_popular_summary","slot":"13","completed":True,"started_at":at,"updated_at":at,"rows":[row]}
        saved=[]
        self.assertEqual(publish_intraday(report,lambda _:None,lambda data,key:saved.append(data)),1)
        self.assertEqual(saved[0]["items"][0]["lines"],lines)
        for invalid in ([],["첫 문장.",None]):
            bad=dict(row,reply=dict(row["reply"],lines=invalid))
            self.assertEqual(publish_intraday(dict(report,rows=[bad]),lambda _:None,lambda *_:None),0)

    def test_kr_and_us_preserve_feature_title_without_changing_body_or_keyword(self):
        at="2026-12-24T19:02:00+09:00"
        reply={"kind":"news","title":"테스트, 신규 공급계약 체결 기대감에 상승","headline_keyword":"공급계약 기대에 상승","lines":["첫 문장.","둘째 문장.","셋째 문장."]}
        row={"rank":1,"name":"테스트","direction":"상승","change_pct":12,"status":"raw_response","reply":reply,"selected_sources":[{"url":"https://example.com/source"}]}
        report={"feature_only":True,"mode":"private_admin_popular_summary","slot":"19","completed":True,"started_at":at,"updated_at":at,"rows":[row]}
        saved=[]
        self.assertEqual(publish_intraday(report,lambda _:None,lambda data,key:saved.append(data)),1)
        us_item=project(dict(row,ticker="ANT",called_at=at),"2026-12-24",datetime.now(timezone.utc))
        for item in (saved[0]["items"][0],us_item):
            self.assertEqual(item["title"],reply["title"])
            self.assertEqual(item["keyword"],reply["headline_keyword"])
            self.assertEqual(item["lines"],reply["lines"])
        legacy=dict(row,reply={k:v for k,v in reply.items() if k!="title"},ticker="ANT",called_at=at)
        self.assertNotIn("title",project(legacy,"2026-12-24",datetime.now(timezone.utc)))
        saved.clear()
        self.assertEqual(publish_intraday(dict(report,rows=[legacy]),lambda _:None,lambda data,key:saved.append(data)),1)
        self.assertNotIn("title",saved[0]["items"][0])

    def test_feature_title_prompt_isolated_from_legacy_summary_and_keyword_only(self):
        result={"choices":[{"finish_reason":"stop","message":{"content":"{}"}}],"usage":{"total_tokens":1}}
        calls=[]
        class MockResponse(io.StringIO):
            headers={}
        def mock_urlopen(req,timeout):
            calls.append(json.loads(req.data))
            return MockResponse(json.dumps(result))
        stock={"name":"테스트","direction":"상승","reply":{"lines":["첫 문장."]}}
        with patch.dict(kr.os.environ,{"GROQ_API_KEY":"test-only"}), patch.object(kr.urllib.request,"urlopen",mock_urlopen):
            kr.call_groq(stock,[],feature_only=True)
            kr.call_groq(stock,[],summary_previous=[])
            kr.call_groq(stock,[],keyword_only=True)
            kr.call_groq(stock,[])
            us.call({"name":"테스트"},"2026-12-24",None)
        prompts=[payload["messages"][0]["content"] for payload in calls]
        suffix=kr._wire_taxonomy_instruction(kr._load_wire_taxonomy(),[])
        self.assertEqual(prompts[0],kr.PROMPT+kr.FEATURE_TITLE_PROMPT+suffix)
        self.assertEqual(prompts[1:4],[kr.SUMMARY_PROMPT+suffix,kr.KEYWORD_PROMPT,kr.PROMPT+suffix])
        self.assertIn(kr.FEATURE_TITLE_PROMPT,prompts[4])
        self.assertTrue(all(payload["model"]==kr.MODEL for payload in calls))

    def test_us_feature_five_percent_isolated_from_domestic(self):
        self.assertTrue(all(us.feature_move(rate) for rate in (-10, -5.01, -5, 5, 5.01, 10)))
        self.assertFalse(any(us.feature_move(rate) for rate in (-4.999, 0, 4.999, None, True, "5", float("nan"), float("inf"))))
        self.assertTrue(kr.feature_move(10))
        self.assertTrue(kr.feature_move(-10))
        self.assertFalse(kr.feature_move(5))
        self.assertFalse(kr.feature_move(-5))
        row={"ticker":"ANT","name":"앤트로픽","status":"raw_response","called_at":"2026-12-24T06:02:00+09:00",
             "reply":{"kind":"news","title":"앤트로픽 공급 계약 체결","headline_keyword":"신규 공급 계약 체결","lines":["첫 문장.","둘째 문장.","셋째 문장."]},
             "selected_sources":[{"url":"https://example.com/source"}]}
        at=datetime.now(timezone.utc)
        for rate in (5,-5):
            item=project(dict(row,change_pct=rate),"2026-12-23",at)
            self.assertTrue(item["feature_only"])
            self.assertEqual(item["change_pct"],rate)
            self.assertEqual(item["title"],row["reply"]["title"])
            self.assertEqual(item["keyword"],row["reply"]["headline_keyword"])
            self.assertEqual(item["lines"],row["reply"]["lines"])
            self.assertEqual(item["sources"],row["selected_sources"])
        self.assertIsNone(project(dict(row,change_pct=5,selected_sources=[]),"2026-12-23",at))
        self.assertIsNone(project(dict(row,change_pct=4.999),"2026-12-23",at))

    def test_kr_holiday_skips_slots_and_rank(self):
        for stamp in (datetime(2026,12,31,15,30,tzinfo=kr.KST), datetime(2027,1,1,10,0,tzinfo=kr.KST)):
            self.assertIsNone(kr.scheduled_slot(stamp))
            with self.assertRaises(ValueError):
                kr.rank10(self._kr_board(stamp), stamp, limit=20)

    def test_kr_six_slots_and_existing_close(self):
        at=lambda hour, minute=0:datetime(2026,12,30,hour,minute,tzinfo=kr.KST)
        self.assertEqual(kr.INTRADAY_SLOTS,{10,12,14,16,18,20})
        for hour in sorted(kr.INTRADAY_SLOTS):
            slot=f"{hour:02d}"
            self.assertEqual(kr.scheduled_slot(at(hour),slot),slot)
            self.assertEqual(kr.scheduled_slot(at(hour,12),slot),slot)
            self.assertIsNone(kr.scheduled_slot(at(hour,13),slot))
        self.assertEqual(kr.scheduled_slot(at(15,30)),"close")
        self.assertEqual(kr.scheduled_slot(at(15,42)),"close")
        self.assertIsNone(kr.scheduled_slot(at(15,30),"16"))
        for hour in (9,11,13,19):
            self.assertIsNone(kr.scheduled_slot(at(hour)))
        self.assertIsNone(kr.scheduled_slot(datetime(2027,1,2,12,tzinfo=kr.KST),"12"))

    @staticmethod
    def _kr_board(at,prefix="테스트",count=20):
        return {"ok":True,"market":"kr","window":"1m","rank_as_of":at.isoformat(),
                "items":[{"rank":i+1,"name":prefix+str(i+1),"change_pct":10 if i==0 else -10}
                         for i in range(count)]}

    def test_kr_capture_regular_after_hours_and_final_original(self):
        at=lambda h,m=0,day=30:datetime(2026,12,day,h,m,tzinfo=kr.KST)
        board=self._kr_board
        snapshots={kr.RANK_KEY:board(at(15,29),"종가"),kr.AFTER_HOURS_RANK_KEY:board(at(16),"시간외")}
        reads=[]
        def read(key):
            reads.append(key)
            return snapshots.get(key)
        _,pinned=kr.capture_rank(read,at(15,33),"close")
        self.assertEqual(reads,[kr.RANK_KEY])
        self.assertEqual(pinned[0],at(15,29))
        self.assertEqual(pinned[1][0]["name"],"종가1")
        reads.clear()
        _,pinned=kr.capture_rank(read,at(16,1),"16")
        self.assertEqual(reads,[kr.RANK_KEY,kr.AFTER_HOURS_RANK_KEY])
        self.assertEqual(pinned[0],at(16))
        self.assertEqual(pinned[1][0]["name"],"시간외1")
        snapshots[kr.AFTER_HOURS_RANK_KEY]=board(at(18),"시간외",19)
        with self.assertRaisesRegex(ValueError,"ranking_unavailable_or_stale"):
            kr.capture_rank(read,at(18,1),"18")
        snapshots[kr.AFTER_HOURS_RANK_KEY]=board(at(18),"시간외")
        self.assertEqual(kr.capture_rank(read,at(18,1),"18")[1][0],at(18))
        snapshots[kr.AFTER_HOURS_RANK_KEY]=board(at(20),"마지막")
        self.assertEqual(kr.capture_rank(read,at(20,8),"20")[1][0],at(20))
        snapshots[kr.AFTER_HOURS_RANK_KEY]=board(at(20,1),"장후오류")
        with self.assertRaisesRegex(ValueError,"ranking_unavailable_or_stale"):
            kr.capture_rank(read,at(20,8),"20")
        snapshots[kr.AFTER_HOURS_RANK_KEY]=board(at(19,57),"오래된")
        with self.assertRaisesRegex(ValueError,"ranking_unavailable_or_stale"):
            kr.capture_rank(read,at(20,8),"20")
        snapshots[kr.RANK_KEY]=board(at(10),"정규")
        self.assertEqual(kr.capture_rank(read,at(10,1),"10")[1][0],at(10))
        snapshots[kr.RANK_KEY]=board(at(10,day=29),"전일")
        with self.assertRaisesRegex(ValueError,"ranking_unavailable_or_stale"):
            kr.capture_rank(read,at(10,1),"10")

    def test_kr_prior_reports_include_close_legacy_and_elapsed_slots(self):
        day="2026-12-30"
        called=day+"T15:31:00+09:00"
        reports={}
        for slot,name in (("10","오전"),("11","구슬롯"),("14","오후"),("close","종가"),("18","지연실행"),("20","미래")):
            reports[kr.slot_key(day,slot)]={"slot":slot,"rows":[{"name":name,"called_at":called}]}
        reports[kr.slot_key(day,"12")]={"slot":"12","rows":[{"name":"전일", "called_at":"2026-12-29T12:01:00+09:00"}]}
        # A queued 16:00 worker acquired the lock after an 18:00 worker; don't re-call any already attempted ticker.
        prior=kr.same_day_reports(reports.get,day,"16",datetime(2026,12,30,18,5,tzinfo=kr.KST))
        self.assertEqual(kr.analyzed_names(prior,day),{"오전","구슬롯","오후","종가","지연실행"})

    def test_kr_common_lock_serializes_two_service_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            waiting,acquired=threading.Event(),threading.Event()
            def second():
                waiting.set()
                with kr.analysis_lock(directory):
                    acquired.set()
            with kr.analysis_lock(directory):
                worker=threading.Thread(target=second)
                worker.start()
                self.assertTrue(waiting.wait(2))
                self.assertFalse(acquired.wait(.1))
            worker.join(2)
            self.assertTrue(acquired.is_set())
        unit_dir=Path(__file__).resolve().parents[1]/"ops/systemd"
        unit_files=["gaemigtp-kr-popular-full10-test.service"]+[f"gaemigtp-kr-popular-full10-test-{slot:02d}.service" for slot in sorted(kr.INTRADAY_SLOTS)]
        for file in unit_files:
            text=(unit_dir/file).read_text()
            self.assertIn("StateDirectory=gaemigtp-kr-popular-analysis",text)
            self.assertIn("StateDirectoryMode=0700",text)
            # Both existing gateway workflow source/target path allowlists exclude @.
            deploy_path="ops/systemd/"+file
            self.assertRegex(deploy_path,r"^[A-Za-z0-9_./-]{1,220}$")
            self.assertRegex(deploy_path,r"^[A-Za-z0-9_./-]{1,230}$")
            exec_line=next(line for line in text.splitlines() if line.startswith("ExecStart="))
            if file == unit_files[0]:
                self.assertNotIn("--slot",exec_line)
            else:
                slot=file.rsplit("-",1)[1].removesuffix(".service")
                self.assertTrue(exec_line.endswith(" --slot "+slot),exec_line)
        self.assertFalse((unit_dir/"gaemigtp-kr-popular-full10-test@.service").exists())

    def test_kr_main_pins_before_wait_and_rechecks_report_after_lock(self):
        from backend import us_news_shared
        day="2026-12-30"
        rank_at=datetime(2026,12,30,16,0,tzinfo=kr.KST)
        acquired_at=datetime(2026,12,30,16,45,tzinfo=kr.KST)
        captured=self._kr_board(rank_at,"시간외")
        slot_key=kr.slot_key(day,"16")
        events=[]
        state={"locked":False,"repeat":False}
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):
                return acquired_at if state["locked"] else rank_at
        def read(key):
            events.append(("read",key,state["locked"]))
            if key==kr.AFTER_HOURS_RANK_KEY:return captured
            if key==kr.RANK_KEY:return self._kr_board(datetime(2026,12,30,15,30,tzinfo=kr.KST),"종가")
            if key==slot_key and state["locked"] and state["repeat"]:return {"slot":"16","rows":[]}
            if key==kr.slot_key(day,"close") and state["locked"]:
                return {"slot":"close","rows":[{"name":"마감분석","called_at":day+"T16:10:00+09:00"}]}
            return None
        @contextmanager
        def lock():
            self.assertTrue(any(e[1]==kr.AFTER_HOURS_RANK_KEY and not e[2] for e in events if e[0]=="read"))
            state["locked"]=True
            try:yield
            finally:state["locked"]=False
        def run(data,now,collect,**kwargs):
            events.append(("run",state["locked"]))
            self.assertTrue(state["locked"])
            self.assertEqual(now,rank_at)
            self.assertEqual(kwargs["pinned"][0],rank_at)
            self.assertEqual(kwargs["summary_slot"],"16")
            self.assertIn("마감분석",kr.analyzed_names(kwargs["earlier"],day))
            return {"rank_as_of":rank_at.isoformat(),"calls":0,"completed":True}
        with patch.object(kr.dt,"datetime",Clock),patch.object(kr,"storage_environment"),patch.object(us_news_shared,"read_r2_json",read),patch.object(kr,"analysis_lock",lock),patch.object(kr,"run",run):
            self.assertEqual(kr.main("16"),0)
            self.assertEqual(len([e for e in events if e[0]=="run"]),1)
            state["repeat"]=True
            self.assertEqual(kr.main("16"),0)
            self.assertEqual(len([e for e in events if e[0]=="run"]),1)

    def test_new_kr_feature_slots_publish_only_qualified_articles(self):
        row={"rank":1,"name":"테스트","direction":"상승","change_pct":10,"status":"raw_response",
             "reply":{"headline_keyword":"수요 증가 기대에 상승","lines":["첫 문장.","둘째 문장.","셋째 문장."]},
             "selected_sources":[{"url":"https://example.com/source"}]}
        for hour in (10,12,14,16,18,20):
            saved=[];slot=f"{hour:02d}";at=f"2026-12-30T{slot}:02:00+09:00"
            report={"feature_only":True,"mode":"private_admin_popular_summary","slot":slot,"completed":True,
                    "started_at":at,"updated_at":at,"rows":[row]}
            self.assertEqual(publish_intraday(report,lambda _:None,lambda data,key:saved.append(data)),1)
            self.assertEqual(saved[0]["items"][0]["id"],f"kr-popular-intraday-2026-12-30-{slot}-1")
            self.assertEqual(publish_intraday(dict(report,rows=[dict(row,change_pct=9.999)]),lambda _:None,lambda *_:None),0)

    def test_us_projection_observed_direction(self):
        r={"ticker":"ANT","name":"앤트로픽","change_pct":-12,"status":"raw_response","called_at":"2026-12-24T06:02:00+09:00","reply":{"kind":"news","headline_keyword":"하락 원인","lines":["첫 문장.","둘째 문장.","셋째 문장."]},"selected_sources":[{"url":"https://example.com/source"}]}
        item=project(r,"2026-12-23",datetime.now(timezone.utc))
        self.assertEqual(item["change_pct"],-12)
        self.assertTrue(item["feature_only"])
        self.assertEqual(len(item["lines"]),3)

class ArticleRelatedMetadataTests(unittest.TestCase):
    def test_canonical_article_tags_without_ticker_affiliation(self):
        from backend.us_macro_news import article_related_fields
        fields=article_related_fields({"related_sectors":["정보기술","임의 섹터"],"related_themes":["반도체","없는 업종"]})
        self.assertEqual(fields["article_related_labels"],["정보기술","반도체"])
        self.assertEqual(article_related_fields({"related_sectors":[],"related_themes":[]}),{"article_related_labels":[]})
        self.assertEqual(article_related_fields({"headline_keyword":"반도체","ticker":"NVDA"}),{})

if __name__=="__main__":unittest.main()
