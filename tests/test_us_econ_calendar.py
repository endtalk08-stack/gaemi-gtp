"""US economic calendar: Korean names as the filter, number format, request pacing and daily cap."""
import datetime as dt
import io
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path

import backend.us_econ_calendar as job

NOW = dt.datetime(2026, 12, 4, 13, 0, tzinfo=dt.timezone.utc)      # 22:00 KST, before payrolls


def row(title, when, importance=0, actual=None, forecast=None, previous=None, scale=None, unit=None, id_="1"):
    return {"id": id_, "title": title, "date": when, "importance": importance, "actual": actual,
            "forecast": forecast, "previous": previous, "scale": scale, "unit": unit}


ROWS = [
    row("Non Farm Payrolls", "2026-12-04T13:30:00.000Z", 1, None, 90, 165, "K", id_="1"),
    row("Goods Trade Balance Adv", "2026-11-27T13:30:00.000Z", 0, -149.5, -133, -134.9, "B", "$", id_="2"),
    row("Retail Inventories Ex Autos MoM Adv", "2026-11-27T13:30:00.000Z", 0, 0.6, None, 0.4, None, "%", id_="3"),
    row("MBA 30-Year Mortgage Rate", "2026-12-02T12:00:00.000Z", 0, None, None, 7.38, None, "%", id_="4"),
    row("USDA Pork Net Export Sales", "2026-12-03T13:30:00.000Z", 0, None, None, 34.6, "K", id_="5"),
    row("Some New High Importance Index", "2026-12-05T15:00:00.000Z", 1, id_="6"),
]


class BuildTest(unittest.TestCase):
    def test_list_is_the_filter_and_names_are_korean(self):
        items = job.build(ROWS, {}, translate_names=lambda names: ["새 지표 지수"] * len(names))
        self.assertEqual([i["title"] for i in items],
                         ["상품수지 (속보)", "비농업 고용", "새 지표 지수"])   # mortgage, pork, unlisted medium: out
        trade = items[0]
        self.assertEqual((trade["actual"], trade["forecast"], trade["previous"]), ("-149.5B", "-133B", "-134.9B"))
        self.assertEqual(items[1]["importance"], 3)
        self.assertEqual((items[1]["actual"], items[1]["forecast"]), (None, "90K"))

    def test_unknown_high_importance_is_translated_once(self):
        cache, calls = {}, []
        def translate(names):
            calls.append(names)
            return ["새 지표 지수"]
        job.build(ROWS, cache, translate)
        job.build(ROWS, cache, translate)
        self.assertEqual(len(calls), 1)
        self.assertEqual(cache["Some New High Importance Index"], "새 지표 지수")

    def test_window_is_this_month_for_40_days(self):
        start, end = job.window(NOW)
        self.assertEqual(dt.datetime.fromtimestamp(start, job.KST).strftime("%Y-%m-%d %H:%M"), "2026-12-01 00:00")
        self.assertLess(end - start, 40 * 86400)



FED_DECEMBER_HTML = """
<html><body>
<h1>Calendar</h1><h1>December 2026</h1>
<h2>Speeches</h2><div>Time:</div><div>Release Date(s):</div>
<div>2:15 p.m.</div><div>Speech - Governor Lisa D. Cook</div>
<div>Continuous Improvement in Financial Stability Analysis</div>
<div>At A Conversation with Governor Lisa D. Cook hosted by NYABE</div><div>11</div>
<div>2:00 p.m.</div><div>Discussion - Governor Christopher J. Waller</div>
<div>Payments</div><div>At the Atlantic Council's 2026 Transatlantic Forum</div><div>11</div>
<h2>Testimony</h2><div>Time:</div><div>Release Date(s):</div>
<div>10:00 a.m.</div><div>Testimony - Vice Chair for Supervision Michelle W. Bowman</div>
<div>Hearing on Oversight of Prudential Regulators</div><div>Before the U.S. House Financial Services Committee</div><div>1</div>
<h2>FOMC Meetings</h2><div>Time:</div><div>Release Date(s):</div>
<div>2:30 p.m.</div><div>FOMC Press Conference</div><div>9</div>
<div>2:00 p.m.</div><div>FOMC Meeting</div><div>Two-day meeting, December 8 - 9</div><div>Press Conference</div><div>9</div>
<h2>Board Meetings</h2><div>Time:</div><div>Release Date(s):</div>
<div>10:00 a.m.</div><div>Open Board Meeting</div><div>10</div>
</body></html>
"""


# Calendar row as published in the Fed's December 2026 official monthly calendar.
FED_MINUTES_DECEMBER_HTML = FED_DECEMBER_HTML.replace(
    "<div>2:30 p.m.</div><div>FOMC Press Conference</div>",
    "<div>2:00 p.m.</div><div>FOMC Minutes</div>"
    "<div>Meeting of December 8-9</div><div>30</div>"
    "<div>2:30 p.m.</div><div>FOMC Press Conference</div>",
)

class FedCalendarScheduleTest(unittest.TestCase):
    def test_official_speeches_testimony_and_fomc_press_conference_use_eastern_time(self):
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        events = job.build_fed_events([{"year": 2026, "month": 12, "html": FED_DECEMBER_HTML}], now)
        self.assertEqual([item["event_type"] for item in events],
                         ["testimony", "fomc_press_conference", "speech", "speech"])
        testimony = next(item for item in events if item["event_type"] == "testimony")
        press = next(item for item in events if item["event_type"] == "fomc_press_conference")
        lisa = next(item for item in events if item.get("speaker") == "리사 쿡")
        waller = next(item for item in events if item.get("speaker") == "크리스토퍼 월러")
        self.assertEqual(testimony["title"], "연준 의회 증언 · 미셸 보먼")
        self.assertEqual(testimony["time"], "2026-12-01T15:00:00Z")
        self.assertEqual(press["title"], "연준 기자회견")
        self.assertEqual(press["time"], "2026-12-09T19:30:00Z")
        self.assertEqual(lisa["time"], "2026-12-11T19:15:00Z")  # 14:15 EST -> 04:15 KST next day.
        self.assertIn("Continuous Improvement", lisa["detail"])
        self.assertEqual(waller["time"], "2026-12-11T19:00:00Z")
        self.assertTrue(all(item["kind"] == "fed_event" and item["id"].startswith("fed:") for item in events))


    def test_official_minutes_follow_real_release_time_and_are_not_an_extra_press_conference(self):
        now = dt.datetime(2026, 12, 30, 14, 10, tzinfo=dt.timezone.utc)
        page = {"year": 2026, "month": 12, "html": FED_MINUTES_DECEMBER_HTML}
        events = job.build_fed_events([page, page], now)
        minutes, = [event for event in events if event["event_type"] == "fomc_minutes"]
        self.assertEqual((minutes["kind"], minutes["title"], minutes["time"], minutes["speaker"],
                          minutes["detail"], minutes["source"], minutes["importance"]),
                         ("fed_event", "FOMC 의사록", "2026-12-30T19:00:00Z", "",
                          "Meeting of December 8-9", "연준 공식 일정", 3))
        self.assertEqual(len([event for event in events if event["event_type"] == "fomc_press_conference"]), 1)
        self.assertEqual(dt.datetime.fromisoformat(minutes["time"].replace("Z", "+00:00")).astimezone(job.KST)
                         .strftime("%Y-%m-%d %H:%M"), "2026-12-31 04:00")

    def test_minutes_replace_only_same_time_tradingview_duplicate(self):
        now = dt.datetime(2026, 12, 30, 14, 10, tzinfo=dt.timezone.utc)
        fed = next(event for event in job.build_fed_events(
            [{"year": 2026, "month": 12, "html": FED_MINUTES_DECEMBER_HTML}], now)
            if event["event_type"] == "fomc_minutes")
        tv_duplicate = {"id": "tv:minutes", "time": "2026-12-30T19:00:00.000Z",
                        "title": "FOMC 의사록", "en": "FOMC Minutes"}
        other_time = {"id": "tv:other", "time": "2026-12-30T19:30:00Z", "title": "FOMC 의사록"}
        unrelated = {"id": "tv:rate", "time": fed["time"], "title": "연준 기준금리 결정"}
        merged = job.combine_schedule_items([tv_duplicate, other_time, unrelated], [], [], [fed])
        self.assertEqual({item["id"] for item in merged}, {fed["id"], "tv:other", "tv:rate"})

    def test_minutes_upcoming_news_uses_existing_0710_window_without_ai(self):
        now = dt.datetime(2026, 12, 29, 22, 10, tzinfo=dt.timezone.utc)  # 12/30 07:10 KST
        fed = {"id": "fed:minutes", "kind": "fed_event", "event_type": "fomc_minutes",
               "time": "2026-12-30T19:00:00Z", "title": "FOMC 의사록"}
        speech = {"id": "fed:speech", "kind": "fed_event", "event_type": "speech",
                  "time": "2026-12-30T18:00:00Z", "title": "연준 위원 발언"}
        dup = {"id": "tv:minutes", "time": "2026-12-30T19:00:00.000Z",
               "title": "FOMC 의사록", "en": "FOMC Minutes"}
        state = {"items": [dup], "fed_events": [fed, speech]}
        self.assertEqual(job.upcoming_news(state, now-dt.timedelta(minutes=1)), [])
        rows = job.upcoming_news(state, now)
        self.assertEqual({r["event_id"] for r in rows}, {"fed:minutes","fed:speech"})
        row = next(r for r in rows if r["event_id"]=="fed:minutes")
        self.assertEqual(row["category"], "일정")
        self.assertEqual(row["event_id"], "fed:minutes")
        self.assertEqual(row["keyword"], "FOMC 의사록 발표 예정")
        self.assertEqual(row["title"], "미국 연방준비제도는 내일 4시(한국시간)에 FOMC 의사록을 공개할 예정이다.")
        self.assertEqual(row["issues"], ["04:00 발표 예정"])
        self.assertNotIn("indicator_intro", row)
        self.assertEqual(job.upcoming_news(state, now+dt.timedelta(minutes=1)), [])
        state["news"] = [row]
        release = dt.datetime(2026, 12, 30, 19, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(job.prune_schedule_news(state, release-dt.timedelta(seconds=1), lambda *args: None), 0)
        self.assertEqual(job.prune_schedule_news(state, release, lambda *args: None), 1)
        self.assertEqual(state["news"], [])
        self.assertEqual(job.upcoming_news({"fed_events": [fed]}, release), [])

    def test_minutes_already_announced_by_tradingview_is_not_repeated(self):
        now = dt.datetime(2026, 12, 29, 22, 10, tzinfo=dt.timezone.utc)
        fed = {"id":"fed:minutes", "kind":"fed_event", "event_type":"fomc_minutes",
               "time":"2026-12-30T19:00:00Z", "title":"FOMC 의사록"}
        existing={"category":"일정","event_time":"2026-12-30T19:00:00.000Z",
                  "title":"미국 FOMC 의사록이 내일 발표된다."}
        self.assertEqual(job.upcoming_news({"fed_events":[fed],"news":[existing]},now),[])

    def test_fed_press_testimony_and_rate_decision_reminders(self):
        now=dt.datetime(2026,12,29,22,10,tzinfo=dt.timezone.utc)
        press={"id":"fed:press","kind":"fed_event","event_type":"fomc_press_conference",
               "title":"연준 기자회견","time":"2026-12-30T19:30:00Z"}
        test={"id":"fed:test","kind":"fed_event","event_type":"testimony",
              "title":"연준 의회 증언 · 미셸 보먼","speaker":"미셸 보먼","time":"2026-12-30T15:00:00Z"}
        rate={"id":"rate","title":"금리","en":"Interest Rate","time":"2026-12-30T19:00:00Z",
              "actual":None,"forecast":"4.25%","previous":"4%"}
        duplicate={"id":"tv:press","title":"연준 기자회견","time":press["time"]}
        news=job.upcoming_news({"fed_events":[press,test],"items":[rate,duplicate]},now)
        by_id={r["event_id"]:r for r in news}
        self.assertEqual(set(by_id),{"fed:press","fed:test","rate"})
        self.assertIn("FOMC 기자회견을 열 예정이다",by_id["fed:press"]["title"])
        self.assertIn("미셸 보먼 연준 위원은",by_id["fed:test"]["title"])
        self.assertEqual(by_id["rate"]["keyword"],"FOMC 기준금리 결정 예정")
        self.assertIn("FOMC 기준금리 결정",by_id["rate"]["title"])

    def test_eastern_daylight_saving_conversion_is_applied(self):
        june_html = """
        <html><body><h1>Calendar</h1><h1>June 2026</h1><h2>Speeches</h2><div>Time:</div><div>Release Date(s):</div>
        <div>2:15 p.m.</div><div>Speech - Governor Lisa D. Cook</div>
        <div>June policy remarks</div><div>11</div></body></html>
        """
        now = dt.datetime(2026, 6, 10, 12, 0, tzinfo=dt.timezone.utc)
        events = job.build_fed_events([{"year": 2026, "month": 6, "html": june_html}], now)
        self.assertEqual(events[0]["time"], "2026-06-11T18:15:00Z")  # 14:15 EDT -> 03:15 KST next day.

    def test_official_press_conference_replaces_only_the_matching_tradingview_row(self):
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        fed = {"id": "fed:press", "kind": "fed_event", "event_type": "fomc_press_conference",
               "time": "2026-12-09T19:30:00Z", "title": "연준 기자회견"}
        tv_duplicate = {"id": "tv:press", "time": fed["time"], "title": "연준 기자회견"}
        other = {"id": "tv:rate", "time": fed["time"], "title": "연준 기준금리 결정"}
        combined = job.combine_schedule_items([tv_duplicate, other], [], [], [fed])
        self.assertEqual([item["id"] for item in combined], ["tv:rate", "fed:press"])








class FedCalendarFetchTest(unittest.TestCase):
    def test_fetches_current_and_next_kst_month_pages(self):
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        requested = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()

        def opener(request, timeout):
            requested.append(request.full_url)
            return Response(b"<html>Calendar</html>")

        pages = job.fetch_fed_calendar(now, opener=opener)
        self.assertEqual([(page["year"], page["month"]) for page in pages], [(2026, 12), (2027, 1)])
        self.assertEqual(requested, [
            "https://www.federalreserve.gov/newsevents/2026-december.htm",
            "https://www.federalreserve.gov/newsevents/2027-january.htm",
        ])


class FedCalendarRunTest(unittest.TestCase):

    def test_minutes_format_upgrade_refreshes_only_fed_cache_before_hourly_due(self):
        now = dt.datetime(2026, 12, 30, 14, 10, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            job.write_state({
                "day": now.astimezone(job.KST).date().isoformat(), "requests": 0,
                "fetched_at": now.isoformat(), "earnings_fetched_at": now.isoformat(),
                "analyst_fetched_at": now.isoformat(), "corp_fetched_at": now.isoformat(),
                "fed_calendar_fetched_at": now.isoformat(),
                "items": [], "earnings": [], "corp": [], "fed_events": [],
            }, state_path)
            uploads, calls = [], []
            def fed_fetch(_now):
                calls.append(_now)
                return [{"year": 2026, "month": 12, "html": FED_MINUTES_DECEMBER_HTML}]
            kwargs = dict(
                fetcher=lambda _now: self.fail("must not call TradingView"),
                earnings_fetcher=lambda _now, symbols=None: self.fail("must not call earnings API"),
                analyst_fetcher=lambda: [], analyst_top100_path=Path(tmp) / "missing-ranking.json",
                translate_names=lambda names: self.fail("must not translate"),
                state_path=state_path, fed_calendar_fetcher=fed_fetch,
                upload=lambda payload, key: uploads.append((key, payload)),
            )
            job.run(now, **kwargs)
            minutes, = [event for key, payload in uploads if key == job.OBJECT_KEY
                        for event in payload["items"] if event.get("event_type") == "fomc_minutes"]
            self.assertEqual(minutes["time"], "2026-12-30T19:00:00Z")
            self.assertFalse(any(key == job.NEWS_KEY for key, _ in uploads))
            self.assertEqual(job.read_state(state_path)["fed_calendar_format_version"], job.FED_CALENDAR_FORMAT_VERSION)
            job.run(now + dt.timedelta(minutes=1), **kwargs)
            self.assertEqual(calls, [now])

    def test_official_events_publish_to_existing_calendar_without_news_generation(self):
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state_path = Path(tmp.name) / "state.json"
        press_time = "2026-12-09T19:30:00Z"
        job.write_state({
            "day": now.astimezone(job.KST).date().isoformat(), "requests": 0,
            "fetched_at": now.isoformat(), "earnings_fetched_at": now.isoformat(),
            "analyst_fetched_at": now.isoformat(), "corp_fetched_at": now.isoformat(),
            "items": [{"id": "tv:press", "time": press_time, "title": "연준 기자회견",
                       "importance": 2, "actual": None}],
            "earnings": [], "corp": [],
        }, state_path)
        uploads = []
        pages = [{"year": 2026, "month": 12, "html": FED_DECEMBER_HTML}]
        public_event = {
            "type": "President Schedule", "date": "2026-12-12", "time": "15:00:00",
            "details": "The President attends the 127th Army-Navy Football Game",
            "coverage": "Out-of-Town Travel Pool", "location": "MetLife Stadium",
        }
        job.run(
            now, fetcher=lambda _now: self.fail("Fed schedule must not call TradingView economic API"),
            earnings_fetcher=lambda _now, symbols=None: [],
            analyst_fetcher=lambda: [], analyst_top100_path=Path(tmp.name) / "missing-ranking.json",
            translate_names=lambda names: names, state_path=state_path,
            fed_calendar_fetcher=lambda _now: pages,
            fed_weekly_fetcher=lambda: [
                {"country": "USD", "title": f"FOMC Member {speaker} Speaks", "date": time}
                for speaker, time in (
                    ("Goolsbee", "2026-12-11T09:40:00-05:00"),
                    ("Barkin", "2026-12-11T09:40:00-05:00"),
                    ("Waller", "2026-12-11T14:00:00-05:00"),
                )
            ],
            trump_calendar_fetcher=lambda _now: [
                public_event, public_event,
                {**public_event, "time": None},
                {**public_event, "coverage": "Closed Press"},
                {**public_event, "details": "The President departs the White House"},
                {**public_event, "type": "Pool Report"},
            ],
            upload=lambda payload, key: uploads.append((key, payload)),
        )
        calendar = next(payload for key, payload in uploads if key == job.OBJECT_KEY)
        trump_items = [item for item in calendar["items"] if item.get("kind") == "president_event"]
        self.assertEqual([(item["time"], item["title"]) for item in trump_items],
                         [("2026-12-12T20:00:00Z", "트럼프 육군·해군 풋볼 경기 참석")])
        fed_items = [item for item in calendar["items"] if item.get("kind") == "fed_event"]
        self.assertEqual(len(fed_items), 6)
        self.assertEqual(
            {item["title"] for item in fed_items if item["time"] == "2026-12-11T14:40:00Z"},
            {"연준 발언 · 오스턴 굴스비", "연준 발언 · 톰 바킨"},
        )
        self.assertIn("연준 대담 · 크리스토퍼 월러", {item["title"] for item in fed_items})
        self.assertIn("연준 연설 · 리사 쿡", {item["title"] for item in fed_items})
        self.assertNotIn("tv:press", [item["id"] for item in calendar["items"]])
        saved = job.read_state(state_path)
        self.assertEqual(saved["items"][0]["id"], "tv:press")  # Keep the TradingView source state intact.
        self.assertEqual(len(saved["fed_events"]), 4)
        self.assertFalse(any(key == job.NEWS_KEY for key, _ in uploads))


EARN = [
    {"symbol": "NASDAQ:NVDA", "description": "NVIDIA Corporation", "market_cap_basic": 3.6e12,
     "earnings_release_date": 1796246460, "earnings_release_time": 1, "earnings_per_share_fq": 2.68,
     "earnings_per_share_forecast_fq": 2.490013, "earnings_release_next_date": 1803470400,
     "earnings_release_next_time": 0, "earnings_per_share_forecast_next_fq": 2.88},
    {"symbol": "NYSE:BRK.A", "description": "Berkshire Hathaway Inc.", "market_cap_basic": 1.2e12,
     "earnings_release_next_date": 1796468400, "earnings_release_next_time": -1, "earnings_per_share_forecast_next_fq": 8065.8},
    {"symbol": "NYSE:BRK.B", "description": "Berkshire Hathaway Inc.", "market_cap_basic": 1.2e12,
     "earnings_release_next_date": 1796468400, "earnings_release_next_time": -1, "earnings_per_share_forecast_next_fq": 5.38},
    {"symbol": "OTC:TCEHY", "description": "Tencent", "market_cap_basic": 4e11, "earnings_release_next_date": 1796468400},
    {"symbol": "NYSE:TINY", "description": "Tiny Corp", "market_cap_basic": 2e9, "earnings_release_next_date": 1796468400},
    {"symbol": "NYSE:RY", "description": "Royal Bank Of Canada", "market_cap_basic": 2.6e11,
     "earnings_release_next_date": 1796468400, "earnings_release_next_time": -1},
    {"symbol": "NASDAQ:AVGO", "description": "Broadcom Inc.", "market_cap_basic": 1.5e12,
     "earnings_release_next_date": 1796850900, "earnings_release_next_time": 1, "earnings_per_share_forecast_next_fq": 3.830189},
]


class EarningsTest(unittest.TestCase):
    def test_large_us_companies_with_session_and_eps(self):
        rows = job.build_earnings(EARN, NOW)
        self.assertEqual([(r["title"], r["session"], r["eps_actual"], r["eps_forecast"]) for r in rows],
                         [("엔비디아", "after", "2.68", "2.49"), ("버크셔 해서웨이", "before", None, "8065.80"),
                          ("브로드컴", "after", None, "3.83")])    # OTC, unlisted, Canadian bank, BRK.B duplicate, next quarter: out
        self.assertTrue(all(r["kind"] == "earnings" for r in rows))
        self.assertEqual(rows[0]["symbol"], "NASDAQ:NVDA")
        self.assertEqual(rows[0]["time"],
                         dt.datetime.fromtimestamp(EARN[0]["earnings_release_date"], dt.timezone.utc).isoformat().replace("+00:00", "Z"))

    def test_targeted_earnings_request_uses_existing_endpoint_with_symbols(self):
        captured = {}
        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *args): self.close()
        def opener(request, timeout):
            captured["query"] = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
            return Response(b'{"data":{"data":[]}}')
        self.assertEqual(job.fetch_earnings(NOW, symbols=["NASDAQ:MRVL", "NASDAQ:NVDA"],
                                            api_key="test", opener=opener), [])
        self.assertEqual(captured["query"]["symbols"], ["NASDAQ:MRVL,NASDAQ:NVDA"])
        self.assertNotIn("market", captured["query"])


class EventPollScheduleTest(unittest.TestCase):
    def test_event_relative_offsets_do_not_replay_missed_polls(self):
        when = dt.datetime(2026, 12, 4, 13, 30, tzinfo=dt.timezone.utc)
        item = {"id": "nfp", "time": when.isoformat().replace("+00:00", "Z"), "actual": None}
        poll_state = {}
        self.assertEqual(job.poll_due_items([item], poll_state, when - dt.timedelta(minutes=1),
                                            job._needs_economic_actual), [item])
        job.mark_poll_attempt(poll_state, [item], when - dt.timedelta(minutes=1))
        self.assertEqual(poll_state["nfp"]["next_index"], 1)
        self.assertEqual(job.poll_due_items([item], poll_state, when,
                                            job._needs_economic_actual), [item])
        job.mark_poll_attempt(poll_state, [item], when)
        self.assertEqual(job.poll_due_items([item], poll_state, when + dt.timedelta(minutes=1),
                                            job._needs_economic_actual), [item])
        job.mark_poll_attempt(poll_state, [item], when + dt.timedelta(minutes=1))
        self.assertEqual(job.poll_due_items([item], poll_state, when + dt.timedelta(minutes=2),
                                            job._needs_economic_actual), [])
        self.assertEqual(job.poll_due_items([item], poll_state, when + dt.timedelta(minutes=3),
                                            job._needs_economic_actual), [item])
        # If the service was offline, it makes one catch-up request and jumps to the next future offset.
        late_state = {}
        self.assertEqual(job.poll_due_items([item], late_state, when + dt.timedelta(minutes=17),
                                            job._needs_economic_actual), [item])
        job.mark_poll_attempt(late_state, [item], when + dt.timedelta(minutes=17))
        self.assertEqual(late_state["nfp"]["next_index"], 6)
        job.mark_poll_failure(late_state, [item], when + dt.timedelta(minutes=17))
        self.assertEqual(job.poll_due_items([item], late_state, when + dt.timedelta(minutes=17, seconds=30),
                                            job._needs_economic_actual), [])
        self.assertEqual(job.poll_due_items([item], late_state, when + dt.timedelta(minutes=18),
                                            job._needs_economic_actual), [item])


class IndependentReleasePollingTest(unittest.TestCase):
    def test_economic_and_earnings_events_are_polled_in_the_same_minute(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            state_path = Path(tmp.name) / "state.json"
            now = dt.datetime(2026, 12, 4, 13, 30, tzinfo=dt.timezone.utc)
            event_time = now.isoformat().replace("+00:00", "Z")
            economic_pending = row("Non Farm Payrolls", event_time, 1, None, 90, 70, "K")
            earnings_pending = {"id": "er:CRWD:2026-12-04", "kind": "earnings", "title": "크라우드스트라이크",
                                "time": event_time, "session": "after", "ticker": "CRWD",
                                "symbol": "NASDAQ:CRWD", "eps_actual": None, "eps_forecast": "0.36",
                                "revenue": None, "revenue_forecast": 1642298892}
            job.write_state({
                "day": now.astimezone(job.KST).date().isoformat(), "requests": 0,
                "fetched_at": (now - dt.timedelta(minutes=10)).isoformat(),
                "earnings_fetched_at": (now - dt.timedelta(minutes=10)).isoformat(),
                "analyst_fetched_at": now.isoformat(), "corp_fetched_at": now.isoformat(),
                "items": [job.build([economic_pending], {})[0]], "earnings": [earnings_pending],
            }, state_path)
            calls = {"economic": 0, "earnings": 0, "symbols": None}
            uploads = []
            def economic_fetcher(_now):
                calls["economic"] += 1
                return [row("Non Farm Payrolls", event_time, 1, 120, 90, 70, "K")]
            def earnings_fetcher(_now, symbols=None):
                calls["earnings"] += 1
                calls["symbols"] = symbols
                return [{"symbol": "NASDAQ:CRWD", "description": "CrowdStrike", "market_cap_basic": 2e11,
                         "earnings_release_date": int(now.timestamp()), "earnings_release_time": 1,
                         "earnings_per_share_fq": 0.41, "earnings_per_share_forecast_fq": 0.36,
                         "revenue_fq": 1701000000, "revenue_forecast_fq": 1642298892}]
            result = job.run(now, fetcher=economic_fetcher, earnings_fetcher=earnings_fetcher,
                             analyst_fetcher=lambda: [], translate_names=lambda names: names,
                             upload=lambda payload, key: uploads.append((key, payload)), state_path=state_path,
                             fed_calendar_fetcher=lambda _now: [])
            self.assertEqual(calls["economic"], 1)
            self.assertEqual(calls["earnings"], 1)
            self.assertEqual(calls["symbols"], ["NASDAQ:CRWD"])
            self.assertEqual(result["requests"], 2)
            own = [item for key, payload in uploads if key == job.NEWS_KEY for item in payload["items"]]
            self.assertEqual({item["category"] for item in own}, {"지표", "실적"})
        finally:
            tmp.cleanup()


class PacingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        self.calls = 0
        self.uploads = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_at(self, now):
        def fetcher(n):
            self.calls += 1
            return ROWS
        if not self.state.exists():
            job.write_state({"earnings_fetched_at": NOW.isoformat(),
                             "analyst_fetched_at": NOW.isoformat(),
                             "corp_fetched_at": NOW.isoformat()}, self.state)
        return job.run(now, fetcher=fetcher, upload=lambda p, k: self.uploads.append(p),
                       translate_names=lambda names: ["새 지표 지수"] * len(names),
                       earnings_fetcher=lambda n, symbols=None: [], analyst_fetcher=lambda: [],
                       state_path=self.state, fed_calendar_fetcher=lambda _now: [])

    def test_hourly_and_around_a_release(self):
        self.assertEqual(self.run_at(NOW)["status"], "published")
        self.run_at(NOW + dt.timedelta(minutes=28))  # one-hour reminder may publish; no event API call yet
        self.assertEqual(self.calls, 1)
        # Poll at the event's scheduled minute, then at +1m and +3m.
        self.assertEqual(self.run_at(NOW + dt.timedelta(minutes=29))["status"], "published")
        self.assertEqual(self.run_at(NOW + dt.timedelta(minutes=30))["status"], "published")
        self.assertEqual(self.run_at(NOW + dt.timedelta(minutes=31))["status"], "published")
        self.assertEqual(self.run_at(NOW + dt.timedelta(minutes=32))["status"], "skipped")
        self.assertEqual(self.run_at(NOW + dt.timedelta(minutes=33))["status"], "published")
        self.assertEqual(self.calls, 5)
        self.assertEqual(self.uploads[-1]["items"][1]["title"], "비농업 고용")

    def test_daily_request_cap(self):
        state = {"day": NOW.astimezone(job.KST).date().isoformat(), "requests": job.DAILY_REQUESTS}
        job.write_state(state, self.state)
        self.assertEqual(self.run_at(NOW)["status"], "skipped")
        self.assertEqual(self.calls, 0)

    def test_no_key_no_request(self):
        with self.assertRaises(RuntimeError):
            job.fetch(NOW, api_key=" ")


class ReleaseNewsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        self.uploads = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, rows, now):
        if not self.state.exists():
            job.write_state({"analyst_fetched_at": now.isoformat(),
                             "corp_fetched_at": now.isoformat()}, self.state)
        return job.run(now, fetcher=lambda n: rows, upload=lambda p, k: self.uploads.append((k, p)),
                       translate_names=lambda names: names, state_path=self.state,
                       earnings_fetcher=lambda n, symbols=None: [], analyst_fetcher=lambda: [],
                       fed_calendar_fetcher=lambda _now: [])

    def test_release_keyword_says_what_it_means(self):
        def kw(en, title, a, f, p=None):
            return job.release_keyword({"title": title, "en": en}, {"actual": a, "forecast": f, "previous": p})
        self.assertEqual(kw("Initial Jobless Claims", "신규 실업수당 청구", 181, 195), "고용 견조")
        self.assertEqual(kw("ISM Services PMI", "ISM 서비스업 PMI", 55.8, 54.5), "서비스업 경기 호조")
        self.assertEqual(kw("ADP Employment Change", "ADP 민간고용", 76, 80), "민간고용 둔화")
        self.assertEqual(kw("Core Inflation Rate MoM", "근원 CPI (전월비)", 0.4, 0.3), "근원물가 부담")
        self.assertEqual(kw("EIA Crude Oil Stocks Change", "EIA 원유재고", 3.288, 1), "원유 재고 증가")
        self.assertEqual(kw("Durable Goods Orders Ex Transp MoM Final", "내구재 주문 (운송 제외) (확정)", 0.5, None, 0.5), "내구재 주문 발표")
        self.assertEqual(kw("Dallas Fed Manufacturing Index", "댈러스 연은 제조업지수", 6.8, None, 13.4), "제조업 경기 부진")
        self.assertEqual(kw("Goods Trade Balance Adv", "상품수지 (속보)", -133, -140), "무역적자 축소")
        self.assertEqual(kw("Factory Orders MoM", "공장 주문", 0.4, 0.4), "공장 주문 예상 부합")
        self.assertEqual(kw("Fed Interest Rate Decision", "연준 기준금리 결정", 4.5, 4.5, 4.5), "금리 동결")
        self.assertEqual(kw("Some New Index", "새 지수", 2, 1), "새 지수 예상 상회")

    def test_news_when_a_release_arrives_and_numbers_in_korean(self):
        before = [row("Non Farm Payrolls", "2026-12-04T13:30:00.000Z", 1, None, 90, 165, "K"),
                  row("Goods Trade Balance Adv", "2026-11-27T13:30:00.000Z", 0, -149.5, -133, -134.9, "B", "$", id_="2")]
        self.run_with(before, NOW)
        self.assertFalse([k for k, _ in self.uploads if k == job.NEWS_KEY])     # old releases: no news flood
        after = [row("Non Farm Payrolls", "2026-12-04T13:30:00.000Z", 1, 120, 90, 165, "K")] + before[1:]
        self.run_with(after, NOW + dt.timedelta(minutes=35))
        news = [p for k, p in self.uploads if k == job.NEWS_KEY][-1]["items"]
        self.assertEqual(len(news), 1)
        self.assertEqual(news[0]["title"], "미국 비농업 고용은 12만으로 예상(9만)보다 3만(33.3%) 높았다. 이전(16만 5천)보다 4만 5천(27.3%) 낮아졌다.")
        self.assertEqual(news[0]["keyword"], "비농업 고용 예상 상회")
        self.assertEqual(news[0]["issues"][0], "비농업 고용 예상 상회")
        self.assertEqual(news[0]["published_at"], (NOW + dt.timedelta(minutes=35)).isoformat())
        self.assertEqual(news[0]["event_time"], "2026-12-04T13:30:00.000Z")
        self.assertEqual(news[0]["received_at"], news[0]["published_at"])
        self.assertEqual(news[0]["summary"], "")
        self.assertEqual((news[0]["source"], news[0]["category"], news[0]["url"]), ("개미지티피", "지표", ""))
        self.assertIn("미 국채", news[0]["markets"])
        # The same release is not repeated on the next fetch.
        self.run_with(after, NOW + dt.timedelta(minutes=95))
        self.assertEqual(len([k for k, _ in self.uploads if k == job.NEWS_KEY]), 1)

    def test_korean_numbers(self):
        self.assertEqual(job.ko_number(-149.5, "B", "$"), "-1,495억 달러")
        self.assertEqual(job.ko_number(195, "K", None), "19만 5천")
        self.assertEqual(job.ko_number(0.3, None, "%"), "0.3%")
        self.assertEqual(job.ko_number(55.3, None, None), "55.3")


class EarningsNewsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        self.uploads = []
        self.earn_calls = 0

    def tearDown(self):
        self.tmp.cleanup()

    def run_at(self, now, earn_rows):
        def earnings_fetcher(n, symbols=None):
            self.earn_calls += 1
            return earn_rows
        if not self.state.exists():
            job.write_state({"analyst_fetched_at": now.isoformat(),
                             "corp_fetched_at": now.isoformat()}, self.state)
        return job.run(now, fetcher=lambda n: [], upload=lambda p, k: self.uploads.append((k, p)),
                       translate_names=lambda names: names, state_path=self.state,
                       earnings_fetcher=earnings_fetcher, analyst_fetcher=lambda: [],
                       fed_calendar_fetcher=lambda _now: [])

    def test_news_when_eps_arrives_on_event_relative_poll_offsets(self):
        release = dt.datetime(2026, 12, 2, 21, 5, tzinfo=dt.timezone.utc)      # 장 후 (06:05 KST)
        pending = [{"symbol": "NASDAQ:CRWD", "description": "CrowdStrike", "market_cap_basic": 2e11,
                    "earnings_release_next_date": int(release.timestamp()), "earnings_release_next_time": 1,
                    "earnings_per_share_forecast_next_fq": 0.3607, "revenue_forecast_next_fq": 1642298892}]
        reported = [{"symbol": "NASDAQ:CRWD", "description": "CrowdStrike", "market_cap_basic": 2e11,
                     "earnings_release_date": int(release.timestamp()), "earnings_release_time": 1,
                     "earnings_per_share_fq": 0.41, "earnings_per_share_forecast_fq": 0.3607,
                     "revenue_fq": 1701000000, "revenue_forecast_fq": 1642298892}]
        self.run_at(release - dt.timedelta(hours=2), pending)                # hourly: release scheduled
        self.run_at(release + dt.timedelta(minutes=5), pending)              # hourly again (2 hours later)
        self.assertEqual(self.earn_calls, 2)
        out = self.run_at(release + dt.timedelta(minutes=20), pending)        # inside the window, EPS not in
        self.assertEqual(self.earn_calls, 3)
        self.assertEqual(self.run_at(release + dt.timedelta(minutes=21), pending)["status"], "skipped")  # next 2-minute check is +22
        self.run_at(release + dt.timedelta(minutes=22), reported)
        self.assertEqual(self.earn_calls, 4)
        news = [p for k, p in self.uploads if k == job.NEWS_KEY][-1]["items"]
        self.assertEqual(news[0]["title"], "크라우드스트라이크는 장 후 실적에서 EPS 0.41달러로 예상(0.36달러)보다 13.9% 높았다. 매출은 17억 달러로 예상(16.4억 달러)보다 3.6% 높았다.")
        self.assertEqual(news[0]["summary"], "")
        self.assertEqual(news[0]["issues"], ["EPS 예상치 13.9% 상회"])
        self.assertEqual((news[0]["category"], news[0]["tickers"], news[0]["keyword"]), ("실적", ["CRWD"], "실적 서프라이즈"))
        self.assertEqual(news[0]["published_at"], (release + dt.timedelta(minutes=22)).isoformat())
        self.assertEqual(news[0]["event_time"], release.isoformat().replace("+00:00", "Z"))
        self.assertEqual(news[0]["received_at"], news[0]["published_at"])
        # EPS and revenue in: stop event polling, and do not repeat the news.
        calls = self.earn_calls
        self.run_at(release + dt.timedelta(minutes=60), reported)
        self.assertEqual(self.earn_calls, calls)
        self.assertEqual(len([k for k, _ in self.uploads if k == job.NEWS_KEY]), 1)


class EarningsTwoMinutePollTest(unittest.TestCase):
    """MU 2026-12-18: results came after +20, news waited for the +35 poll. Now checks every 2 minutes to +40."""
    def item(self, tbd=False):
        when = dt.datetime(2026, 12, 17, 21, 1, tzinfo=dt.timezone.utc)
        row = {"id": "er:MU", "time": when.isoformat().replace("+00:00", "Z"), "session": "after",
               "symbol": "NASDAQ:MU", "eps_actual": None, "revenue": None, "revenue_forecast": 6.2e10}
        if tbd:
            row["time_tbd"] = True
        return when, row

    def due_minutes(self, item, when, until=45):
        poll_state, minutes = {}, []
        for minute in range(-1, until + 1):
            now = when + dt.timedelta(minutes=minute)
            due = job.poll_due_items([item], poll_state, now, job._needs_timed_earnings_actual,
                                     job._earnings_poll_offsets)
            if due:
                minutes.append(minute)
                job.mark_poll_attempt(poll_state, due, now, job._earnings_poll_offsets)
        return minutes

    def test_known_time_is_checked_every_two_minutes_until_40(self):
        when, item = self.item()
        self.assertEqual(self.due_minutes(item, when), [-1, 0] + list(range(2, 41, 2)))

    def test_time_tbd_is_not_polled_around_the_stand_in_clock(self):
        when, item = self.item(tbd=True)
        self.assertEqual(self.due_minutes(item, when), [])

    def test_stops_once_results_are_in(self):
        when, item = self.item()
        item.update(eps_actual="39.93", revenue=6.36e10)
        self.assertEqual(self.due_minutes(item, when), [])

    def test_economic_events_keep_their_offsets(self):
        when = dt.datetime(2026, 12, 4, 13, 30, tzinfo=dt.timezone.utc)
        item = {"id": "nfp", "time": when.isoformat().replace("+00:00", "Z"), "actual": None}
        poll_state = {}
        job.mark_poll_attempt(poll_state, [item], when + dt.timedelta(minutes=1))
        self.assertEqual(job.poll_due_items([item], poll_state, when + dt.timedelta(minutes=2),
                                            job._needs_economic_actual), [])


class EarningsTbdTenMinutePollTest(unittest.TestCase):
    """시간 미정 rows: every 10 minutes in the usual release hours of that New York date."""
    ORCL = {"id": "er:ORCL:2026-12-14", "kind": "earnings", "title": "오라클", "time": "2026-12-14T12:00:00Z",
            "session": "after", "eps_actual": None, "eps_forecast": "1.89", "symbol": "NYSE:ORCL",
            "ticker": "ORCL", "revenue": None, "revenue_forecast": 21318853021, "time_tbd": True}

    def due_times(self, item, start, end, requests=0):
        tbd_poll, times, now = {}, [], start
        while now <= end:
            due = job.tbd_poll_due_items([item], tbd_poll, now, requests)
            if due:
                times.append(now.astimezone(job.FED_TIMEZONE).strftime("%H:%M"))
                job.mark_tbd_poll(tbd_poll, due, now)
            now += dt.timedelta(seconds=64)          # the timer's real tick
        return times

    def test_after_close_checks_every_10_minutes_from_16_to_19_new_york(self):
        times = self.due_times(self.ORCL, dt.datetime(2026, 12, 14, 20, 0, tzinfo=dt.timezone.utc),
                               dt.datetime(2026, 12, 15, 1, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(times[0], "16:00")
        self.assertTrue(times[-1] <= "19:00")
        self.assertTrue(17 <= len(times) <= 19)
        gaps = [int(b[:2]) * 60 + int(b[3:]) - int(a[:2]) * 60 - int(a[3:]) for a, b in zip(times, times[1:])]
        self.assertTrue(all(9 <= g <= 11 for g in gaps), gaps)

    def test_before_open_window_and_no_session(self):
        before = dict(self.ORCL, session="before")
        times = self.due_times(before, dt.datetime(2026, 12, 14, 10, 0, tzinfo=dt.timezone.utc),
                               dt.datetime(2026, 12, 14, 16, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(times[0], "06:30")
        self.assertTrue(times[-1] <= "09:30")
        none = dict(self.ORCL, session=None)
        self.assertEqual(self.due_times(none, dt.datetime(2026, 12, 14, 0, 0, tzinfo=dt.timezone.utc),
                                        dt.datetime(2026, 12, 15, 4, 0, tzinfo=dt.timezone.utc)), [])

    def test_stops_with_results_known_time_or_tight_daily_cap(self):
        start = dt.datetime(2026, 12, 14, 21, 0, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(hours=1)
        self.assertEqual(self.due_times(dict(self.ORCL, eps_actual="2.04", revenue=22089000000), start, end), [])
        self.assertEqual(self.due_times(dict(self.ORCL, time_tbd=None), start, end), [])
        cap = job.DAILY_REQUESTS - job.EARNINGS_TBD_POLL_RESERVE
        self.assertEqual(self.due_times(self.ORCL, start, end, requests=cap), [])
        self.assertTrue(self.due_times(self.ORCL, start, end, requests=cap - 1))

    def test_run_makes_result_news_within_10_minutes(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            state_path = Path(tmp.name) / "state.json"
            first = dt.datetime(2026, 12, 14, 21, 0, 30, tzinfo=dt.timezone.utc)      # 16:00 New York
            job.write_state({"day": first.astimezone(job.KST).date().isoformat(), "requests": 0,
                             "fetched_at": first.isoformat(), "earnings_fetched_at": first.isoformat(),
                             "analyst_fetched_at": first.isoformat(), "corp_fetched_at": first.isoformat(),
                             "earnings": [self.ORCL]}, state_path)
            release = int(dt.datetime(2026, 12, 14, 12, 0, tzinfo=dt.timezone.utc).timestamp())
            reported = {"symbol": "NYSE:ORCL", "description": "Oracle", "market_cap_basic": 5e11,
                        "earnings_release_date": release, "earnings_release_time": 1,
                        "earnings_per_share_fq": 2.04, "earnings_per_share_forecast_fq": 1.89,
                        "revenue_fq": 22089000000, "revenue_forecast_fq": 21318853021}
            calls, uploads = [], []
            def earnings_fetcher(_now, symbols=None):
                calls.append((_now, symbols))
                if _now >= first + dt.timedelta(minutes=5):
                    return [reported]
                return [dict(reported, earnings_per_share_fq=None, revenue_fq=None,
                             earnings_release_date=None, earnings_release_next_date=release,
                             earnings_release_next_time=1, earnings_per_share_forecast_next_fq=1.89,
                             revenue_forecast_next_fq=21318853021)]
            now = first
            while now < first + dt.timedelta(minutes=12):
                job.run(now, fetcher=lambda n: [], earnings_fetcher=earnings_fetcher, analyst_fetcher=lambda: [],
                        translate_names=lambda names: names, state_path=state_path,
                        upload=lambda payload, key: uploads.append((key, payload)),
                        fed_calendar_fetcher=lambda _now: [])
                now += dt.timedelta(seconds=64)
            self.assertEqual([symbols for _, symbols in calls], [["NYSE:ORCL"], ["NYSE:ORCL"]])
            self.assertLessEqual(calls[1][0] - first, dt.timedelta(minutes=10))
            own = [item for key, payload in uploads if key == job.NEWS_KEY for item in payload["items"]]
            self.assertTrue(any(item.get("category") == "실적" and "EPS 2.04달러" in item["title"] for item in own))
        finally:
            tmp.cleanup()


class EarningsPollAsksPendingTest(unittest.TestCase):
    """MU 2026-12-18: NKE's check went out without MU, though MU still had no results."""
    def pending(self, ticker, symbol, when, **extra):
        return dict({"id": "er:%s:2026-12-18" % ticker, "kind": "earnings", "title": ticker,
                     "time": when.isoformat().replace("+00:00", "Z"), "session": "after", "ticker": ticker,
                     "symbol": symbol, "eps_actual": None, "eps_forecast": "1.00", "revenue": None,
                     "revenue_forecast": 1e9}, **extra)

    def test_other_pending_releases_ride_along_without_extra_requests(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            state_path = Path(tmp.name) / "state.json"
            mu_at = dt.datetime(2026, 12, 17, 21, 1, tzinfo=dt.timezone.utc)
            nke_at = dt.datetime(2026, 12, 17, 21, 15, tzinfo=dt.timezone.utc)
            now = dt.datetime(2026, 12, 17, 21, 45, 30, tzinfo=dt.timezone.utc)   # NKE +30, MU between +40 and +60
            mu = self.pending("MU", "NASDAQ:MU", mu_at)
            nke = self.pending("NKE", "NYSE:NKE", nke_at)
            old = self.pending("ADBE", "NASDAQ:ADBE", mu_at - dt.timedelta(hours=4))       # past 3 hours
            tbd = self.pending("GIS", "NYSE:GIS", dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.timezone.utc),
                               session="before", time_tbd=True)                             # outside 06:30-09:30
            poll = {}
            job.mark_poll_attempt(poll, [mu], now - dt.timedelta(minutes=4), job._earnings_poll_offsets)
            job.mark_poll_attempt(poll, [nke], now - dt.timedelta(minutes=2), job._earnings_poll_offsets)
            job.write_state({"day": now.astimezone(job.KST).date().isoformat(), "requests": 0,
                             "fetched_at": now.isoformat(), "earnings_fetched_at": now.isoformat(),
                             "analyst_fetched_at": now.isoformat(), "corp_fetched_at": now.isoformat(),
                             "earnings": [old, tbd, mu, nke], "earnings_poll": poll}, state_path)
            self.assertEqual([item["id"] for item in job.poll_due_items(
                [mu, nke], poll, now, job._needs_timed_earnings_actual, job._earnings_poll_offsets)], [nke["id"]])
            calls, uploads = [], []
            def earnings_fetcher(_now, symbols=None):
                calls.append(symbols)
                return [{"symbol": "NASDAQ:MU", "description": "Micron", "market_cap_basic": 4e11,
                         "earnings_release_date": int(mu_at.timestamp()), "earnings_release_time": 1,
                         "earnings_per_share_fq": 1.2, "earnings_per_share_forecast_fq": 1.0,
                         "revenue_fq": 1.1e9, "revenue_forecast_fq": 1e9}]
            result = job.run(now, fetcher=lambda n: [], earnings_fetcher=earnings_fetcher,
                             analyst_fetcher=lambda: [], translate_names=lambda names: names,
                             state_path=state_path, upload=lambda payload, key: uploads.append((key, payload)),
                             fed_calendar_fetcher=lambda _now: [])
            self.assertEqual(calls, [["NYSE:NKE", "NASDAQ:MU"]])
            self.assertEqual(result["requests"], 1)
            own = [item for key, payload in uploads if key == job.NEWS_KEY for item in payload["items"]]
            self.assertTrue(any(item.get("tickers") == ["MU"] and item.get("category") == "실적" for item in own))
        finally:
            tmp.cleanup()


class RevisedEarningsNewsTest(unittest.TestCase):
    """ACN 2026-12-17: news said EPS 4.02, TradingView later showed 4.06 after the 6-hour window."""
    ACN = {"id": "er:ACN:2026-12-17", "kind": "earnings", "title": "액센츄어", "time": "2026-12-17T11:38:00Z",
           "session": "before", "eps_actual": "4.02", "eps_forecast": "3.73", "symbol": "NYSE:ACN",
           "ticker": "ACN", "revenue": 18700000000, "revenue_forecast": 18500000000}

    def test_old_article_is_rewritten_with_revised_numbers_keeping_its_time(self):
        first = dt.datetime(2026, 12, 17, 11, 51, 13, tzinfo=dt.timezone.utc)
        article = job.earnings_news(self.ACN, first)
        state, uploads = {}, []
        upload = lambda payload, key: uploads.append(payload)
        job.add_news(state, [article], first, upload)
        later = dt.datetime(2026, 12, 17, 23, 30, tzinfo=dt.timezone.utc)          # past the 6-hour window
        revised = dict(self.ACN, eps_actual="4.06")
        self.assertEqual(job.new_earnings([self.ACN], [revised], later), [])        # old path ignores it
        fixed = job.revised_earnings_news([revised], state["news"], later)
        self.assertEqual(len(fixed), 1)
        job.add_news(state, fixed, later, upload)
        row = state["news"][0]
        self.assertIn("EPS 4.06달러", row["title"])
        self.assertNotIn("4.02", row["title"])
        self.assertEqual(row["published_at"], first.isoformat())
        self.assertEqual(len(state["news"]), 1)
        # Same numbers again: nothing to rewrite.
        self.assertEqual(job.revised_earnings_news([revised], state["news"], later), [])

    def test_no_article_is_created_for_rows_without_one(self):
        later = dt.datetime(2026, 12, 17, 23, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(job.revised_earnings_news([self.ACN], [], later), [])
        self.assertEqual(job.revised_earnings_news([dict(self.ACN, eps_actual=None, revenue=None)], [], later), [])


class EarningsIssueKeywordTest(unittest.TestCase):
    def test_eps_is_one_primary_keyword_with_percentage_and_revenue_fallback(self):
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": 4.42, "eps_forecast": 4.12,
            "revenue": 11.0, "revenue_forecast": 10.0,
        }), ["EPS 예상치 7.3% 상회"])
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": 1.74, "eps_forecast": 1.01,
            "revenue": 23.4, "revenue_forecast": 23.1,
        }), ["EPS 예상치 72.3% 상회"])
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": -0.7, "eps_forecast": -0.5,
            "revenue": 11.0, "revenue_forecast": 10.0,
        }), ["EPS 예상치 40.0% 하회"])
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": None, "eps_forecast": 1.1,
            "revenue": 10.2, "revenue_forecast": 10.0,
        }), ["매출 예상치 2.0% 상회"])
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": 1.1, "eps_forecast": 1.1,
            "revenue": 12.0, "revenue_forecast": 10.0,
        }), ["EPS 예상치 부합"])
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": 1.0, "eps_forecast": 0,
            "revenue": 12.0, "revenue_forecast": 10.0,
        }), ["EPS 예상치 상회"])
        self.assertEqual(job.earnings_issue_tags({
            "eps_actual": 1.0, "eps_forecast": None,
            "revenue": None, "revenue_forecast": None,
        }), ["실적 발표"])


class PartialEarningsNewsTest(unittest.TestCase):
    def test_revenue_first_then_eps_updates_same_article_without_moving_its_publish_time(self):
        now = dt.datetime(2026, 12, 4, 14, 0, tzinfo=dt.timezone.utc)
        revenue_only = {"id": "er:MRVL:2026-12-04", "time": "2026-12-04T13:30:00Z",
                        "title": "마벨", "session": "after", "ticker": "MRVL",
                        "eps_actual": None, "eps_forecast": "1.10",
                        "revenue": 3155200000, "revenue_forecast": 3154100000}
        first = job.earnings_news(revenue_only, now)
        self.assertTrue(first["title"].startswith("마벨은 장 후 실적에서 매출"))
        self.assertEqual(first["summary"], "")
        self.assertEqual(first["published_at"], now.isoformat())
        self.assertEqual(first["issues"], ["매출 예상치 0.03% 상회"])
        later = dict(revenue_only, eps_actual="1.11")
        later_now = now + dt.timedelta(minutes=2)
        self.assertEqual(job.new_earnings([revenue_only], [later], later_now), [later])
        update = job.earnings_news(later, later_now)
        state, uploads = {"news": [first]}, []
        job.add_news(state, [update], later_now, lambda payload, key: uploads.append((key, payload)))
        self.assertEqual(len(state["news"]), 1)
        self.assertEqual(state["news"][0]["published_at"], first["published_at"])
        self.assertEqual(state["news"][0]["updated_at"], later_now.isoformat())
        self.assertIn("EPS", state["news"][0]["title"])
        self.assertEqual(state["news"][0]["summary"], "")
        self.assertEqual(state["news"][0]["issues"], ["EPS 예상치 0.9% 상회"])
        self.assertEqual(state["news"][0]["event_time"], revenue_only["time"])
        self.assertEqual(uploads[-1][0], job.NEWS_KEY)


class ReleaseFlashNewsTest(unittest.TestCase):
    def test_actual_release_is_a_complete_flash_title_without_duplicate_body(self):
        item = {
            "id": "nfp",
            "time": "2026-12-04T13:30:00Z",
            "title": "비농업 고용",
            "en": "Non Farm Payrolls",
            "raw": {"actual": 120, "forecast": 90, "previous": 165, "scale": "K", "unit": None},
        }
        news = job.release_news(item, NOW)
        self.assertEqual(news["title"],
            "미국 비농업 고용은 12만으로 예상(9만)보다 3만(33.3%) 높았다. 이전(16만 5천)보다 4만 5천(27.3%) 낮아졌다.")
        self.assertEqual(news["summary"], "")
        self.assertEqual(news["source"], "개미지티피")
        self.assertTrue(all(not tag.startswith("#") for tag in news["issues"]))

    def test_trade_balance_issue_uses_forecast_comparison_only(self):
        item = {
            "id": "goods-trade-balance",
            "time": "2026-12-08T13:30:00Z",
            "title": "상품수지",
            "en": "Goods Trade Balance",
            "raw": {"actual": -149.7, "forecast": -140.0, "previous": -135.1,
                    "scale": "B", "unit": "USD"},
        }
        self.assertEqual(job.release_news(item, NOW)["issues"], ["상품수지 예상 하회"])
        item["raw"]["forecast"] = None
        self.assertEqual(job.release_news(item, NOW)["issues"], ["상품수지 이전치 하회"])

    def test_month_and_year_comparison_periods_are_preserved_in_issues(self):
        import re
        for en, title in job.NAMES.items():
            if not re.search(r"\((전월비|전년비)\)", title):
                continue
            expected = re.sub(r"\s*\((?:CPI|PPI)\)", "", title)
            expected = re.sub(r"\s*\((전월비|전년비)\)", r" \1", expected)
            for old, new in (("시간당 평균임금", "평균임금"), ("소비자물가", "CPI"),
                             ("생산자물가", "PPI"), ("PCE 물가", "PCE")):
                if expected.startswith(old + " "):
                    expected = new + expected[len(old):]
                    break
            item = {
                "id": en, "time": "2026-12-08T13:30:00Z",
                "title": title, "en": en,
                "raw": {"actual": 1.2, "forecast": 1.1, "previous": 1.0, "unit": "%"},
            }
            with self.subTest(en=en):
                self.assertEqual(job.release_news(item, NOW)["issues"], [expected + " 예상 상회"])

    def test_approved_short_indicator_names_only(self):
        aliases = {
            "연준 기준금리 결정": "금리 결정",
            "시간당 평균임금": "평균임금",
            "경제활동참가율": "경제활동률",
            "JOLTs 구인건수": "JOLTs 구인",
            "소비자물가": "CPI",
            "생산자물가": "PPI",
            "PCE 물가": "PCE",
            "필라델피아 연은 제조업지수": "필라델피아 제조업",
            "뉴욕 엠파이어 제조업지수": "뉴욕 제조업",
            "댈러스 연은 제조업지수": "댈러스 제조업",
            "미시간대 소비자심리": "미시간 소비심리",
            "미시간대 1년 기대인플레이션": "1년 기대물가",
            "월간 재정수지": "재정수지",
            "2년물 국채 입찰": "2년물 입찰",
            "10년물 국채 입찰": "10년물 입찰",
            "30년물 국채 입찰": "30년물 입찰",
        }
        import re
        for en, title in job.NAMES.items():
            original = re.sub(r"\s*\((전월비|전년비)\)", r" \1", title)
            original = re.sub(r"\s*\([^)]*\)", "", original).strip()
            name, _, period = original.rpartition(" ")
            if period not in ("전월비", "전년비"):
                name, period = original, ""
            if name not in aliases:
                continue
            expected = aliases[name] + (" " + period if period else "")
            for actual, forecast, result in [(2, 1, "예상 상회"), (1, 2, "예상 하회"), (1, 1, "예상 부합")]:
                item = {"id": en, "time": "2026-12-08T13:30:00Z", "title": title, "en": en,
                        "raw": {"actual": actual, "forecast": forecast, "previous": 1, "unit": "%"}}
                with self.subTest(en=en, result=result):
                    self.assertEqual(job.release_news(item, NOW)["issues"], [expected + " " + result])

    def test_jobless_claim_issue_tags_are_short_and_distinct(self):
        cases = (
            ("Initial Jobless Claims", "신규 실업수당 청구", "신규 실업수당 예상 하회"),
            ("Continuing Jobless Claims", "계속 실업수당 청구", "계속 실업수당 예상 상회"),
        )
        for en, title, expected in cases:
            item = {
                "id": en,
                "time": "2026-12-04T13:30:00Z",
                "title": title,
                "en": en,
                "raw": {"actual": 180, "forecast": 190 if en == "Initial Jobless Claims" else 175,
                        "previous": 185, "scale": "K", "unit": None},
            }
            with self.subTest(en=en):
                self.assertEqual(job.release_news(item, NOW)["issues"], [expected])


class UpcomingNewsTest(unittest.TestCase):
    """Owner 2026-12-18: 일정 news comes out at 07:10 KST for 07:10 to 07:10 the next day."""

    STATE = {"items": [{"id": "nfp", "time": "2026-12-04T13:30:00Z", "title": "비농업 고용", "actual": None,
                        "raw": {"forecast": 90, "previous": 70, "scale": "K"}},
                       {"id": "ism", "time": "2026-12-04T15:00:00Z", "title": "ISM 서비스업 PMI", "actual": None},
                       {"id": "next", "time": "2026-12-04T22:30:00Z", "title": "소매판매", "actual": None},
                       {"id": "old", "time": "2026-12-03T21:00:00Z", "title": "GDP", "actual": None}],
             "earnings": [{"id": "er:CRWD", "kind": "earnings", "title": "크라우드스트라이크",
                           "time": "2026-12-04T13:05:00Z", "session": "after", "eps_actual": None,
                           "eps_forecast": "0.36", "ticker": "CRWD"},
                          {"id": "er:NKE", "kind": "earnings", "title": "나이키", "time": "2026-12-04T21:15:00Z",
                           "session": "after", "eps_actual": None, "ticker": "NKE"}]}

    def state(self):
        import copy
        return copy.deepcopy(self.STATE)

    def test_nothing_comes_out_before_0710(self):
        state = self.state()
        # 07:09 KST 2026-12-04: still the previous window, whose releases are all past.
        self.assertEqual(job.upcoming_news(state, dt.datetime(2026, 12, 3, 22, 9, tzinfo=dt.timezone.utc)), [])

    def test_0710_issues_the_whole_day_with_today_and_tomorrow(self):
        state = self.state()
        now = dt.datetime(2026, 12, 3, 22, 10, tzinfo=dt.timezone.utc)    # 07:10 KST 2026-12-04
        news = job.upcoming_news(state, now)
        self.assertEqual([n["title"] for n in news], [
            "미국 비농업 고용은 오늘 22시 30분(한국시간)에 발표된다. 예상 9만, 이전 7만이다.",
            "미국 ISM 서비스업 PMI는 내일 0시(한국시간)에 발표된다.",
            "크라우드스트라이크는 오늘 22시 5분(한국시간) 장 후 실적을 발표할 예정이다. EPS 예상은 0.36달러다.",
            "나이키는 내일 6시 15분(한국시간) 장 후 실적을 발표할 예정이다.",
        ])
        self.assertEqual(news[0]["summary"], "")
        self.assertEqual(news[0]["issues"], ["22:30 발표 예정"])
        self.assertEqual(news[3]["issues"], ["06:15 발표 예정"])
        self.assertEqual(news[0]["category"], "일정")
        self.assertEqual({n["published_at"] for n in news}, {now.isoformat()})
        self.assertEqual(job.upcoming_news(state, now + dt.timedelta(minutes=5)), [])     # only once

    def test_next_days_0710_release_waits_for_the_next_issue(self):
        state = self.state()
        news = job.upcoming_news(state, dt.datetime(2026, 12, 3, 22, 10, tzinfo=dt.timezone.utc))
        self.assertNotIn("next", [n["event_id"] for n in news])
        news = job.upcoming_news(state, dt.datetime(2026, 12, 4, 22, 10, tzinfo=dt.timezone.utc))
        self.assertEqual([n["title"] for n in news], ["미국 소매판매는 오늘 7시 30분(한국시간)에 발표된다."])

    def test_a_late_run_issues_only_what_is_still_ahead(self):
        state = self.state()
        # 22:20 KST: the 22:05 earnings has passed; the rest still comes out.
        news = job.upcoming_news(state, dt.datetime(2026, 12, 4, 13, 20, tzinfo=dt.timezone.utc))
        self.assertEqual([n["event_id"] for n in news], ["nfp", "ism", "er:NKE"])

    def test_a_release_with_a_result_is_skipped(self):
        state = self.state()
        state["items"][0]["actual"] = "12만"
        news = job.upcoming_news(state, dt.datetime(2026, 12, 3, 22, 10, tzinfo=dt.timezone.utc))
        self.assertNotIn("nfp", [n["event_id"] for n in news])

    def test_already_issued_rows_are_not_issued_again(self):
        state = self.state()
        state["reminded"] = ["nfp"]      # issued one hour before, under the old rule
        news = job.upcoming_news(state, dt.datetime(2026, 12, 3, 22, 10, tzinfo=dt.timezone.utc))
        self.assertNotIn("nfp", [n["event_id"] for n in news])


class EarningsTimeTbdTest(unittest.TestCase):
    def test_stand_in_clock_is_flagged(self):
        import backend.us_econ_calendar as m
        ts = lambda text: dt.datetime.fromisoformat(text).timestamp()
        # ORCL 2026-12-14: 12:00 UTC (07:00 New York) cannot be an after-close report.
        self.assertTrue(m.earnings_time_tbd(ts("2026-12-14T12:00:00+00:00"), "after"))
        self.assertTrue(m.earnings_time_tbd(ts("2026-12-14T12:00:00+00:00"), None))
        self.assertTrue(m.earnings_time_tbd(ts("2026-12-14T15:00:00+00:00"), "before"))   # 10:00 New York
        self.assertFalse(m.earnings_time_tbd(ts("2026-12-01T21:05:00+00:00"), "after"))
        self.assertFalse(m.earnings_time_tbd(ts("2026-12-05T11:00:00+00:00"), "before"))  # 06:00 New York
        self.assertFalse(m.earnings_time_tbd(ts("2026-12-14T21:30:00+00:00"), None))

    def test_build_marks_and_reminder_hides_the_stand_in_clock(self):
        import backend.us_econ_calendar as m
        now = dt.datetime(2026, 12, 14, 9, 0, tzinfo=dt.timezone.utc)
        rows = [{"symbol": "NYSE:ORCL", "description": "Oracle", "market_cap_basic": 5e11,
                 "earnings_release_next_date": int(dt.datetime(2026, 12, 14, 12, tzinfo=dt.timezone.utc).timestamp()),
                 "earnings_release_next_time": 1, "earnings_per_share_forecast_next_fq": 1.89}]
        items = m.build_earnings(rows, now)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["time_tbd"])
        news = m.upcoming_news({"earnings": items}, dt.datetime(2026, 12, 14, 11, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(len(news), 1)
        self.assertNotIn("21시", news[0]["title"])
        self.assertTrue(news[0]["title"].startswith(
            "오라클은 미국 장 마감 후(한국시간 내일 새벽) 실적을 발표할 예정이다."), news[0]["title"])
        self.assertEqual(news[0]["issues"], ["발표 시간 미정"])
        self.assertEqual(news[0]["tickers"], ["ORCL"])

    def test_reminder_without_session_says_time_unknown(self):
        import backend.us_econ_calendar as m
        state = {"earnings": [{"id": "er:XYZ", "kind": "earnings", "title": "엑스", "time": "2026-12-14T12:00:00Z",
                               "session": None, "time_tbd": True, "eps_actual": None, "ticker": "XYZ"}]}
        news = m.upcoming_news(state, dt.datetime(2026, 12, 14, 11, 30, tzinfo=dt.timezone.utc))
        self.assertEqual(news[0]["title"], "엑스는 오늘 실적을 발표할 예정이다. 정확한 발표 시간은 아직 알려지지 않았다.")

    def test_before_open_reminder_says_tonight(self):
        import backend.us_econ_calendar as m
        state = {"earnings": [{"id": "er:ABC", "kind": "earnings", "title": "에이비씨", "time": "2026-12-14T15:00:00Z",
                               "session": "before", "time_tbd": True, "eps_actual": None, "ticker": "ABC"}]}
        news = m.upcoming_news(state, dt.datetime(2026, 12, 13, 22, 10, tzinfo=dt.timezone.utc))   # 07:10 KST
        self.assertEqual(news[0]["title"], "에이비씨는 미국 장 시작 전(한국시간 오늘 밤) 실적을 발표할 예정이다.")


class TbdEarningsResultNewsTest(unittest.TestCase):
    """ORCL 2026-12-15: results came ~9h after the 12:00 UTC stand-in clock and no news was made."""
    ORCL = {"id": "er:ORCL:2026-12-14", "kind": "earnings", "title": "오라클", "time": "2026-12-14T12:00:00Z",
            "session": None, "eps_actual": "2.04", "eps_forecast": "1.89", "symbol": "NYSE:ORCL",
            "ticker": "ORCL", "revenue": 22089000000, "revenue_forecast": 21318853021, "time_tbd": True}

    def test_results_after_polling_ended_still_make_news(self):
        now = dt.datetime(2026, 12, 14, 21, 42, tzinfo=dt.timezone.utc)
        before = dict(self.ORCL, eps_actual=None, revenue=None)
        self.assertEqual(job.new_earnings([before], [self.ORCL], now), [self.ORCL])
        made = job.missing_earnings_news([self.ORCL], [], now)
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0]["tickers"], ["ORCL"])
        self.assertIn("EPS 2.04달러", made[0]["title"])

    def test_missing_news_is_made_once_and_not_for_old_or_unreported_rows(self):
        now = dt.datetime(2026, 12, 14, 21, 45, tzinfo=dt.timezone.utc)
        made = job.missing_earnings_news([self.ORCL], [], now)
        self.assertEqual(job.missing_earnings_news([self.ORCL], made, now), [])
        self.assertEqual(job.missing_earnings_news([dict(self.ORCL, eps_actual=None, revenue=None)], [], now), [])
        late = dt.datetime(2026, 12, 15, 12, 1, tzinfo=dt.timezone.utc)   # past 24 hours
        self.assertEqual(job.missing_earnings_news([self.ORCL], [], late), [])
        timed = dict(self.ORCL, time="2026-12-14T12:00:00Z", time_tbd=None, session="before")
        self.assertEqual(job.missing_earnings_news([timed], [], now), [])   # real clock keeps 6 hours


class MainTest(unittest.TestCase):
    def test_main_does_not_run_tradingview_category_headline_collection(self):
        from unittest.mock import patch
        with patch.object(job, "run", return_value={"status": "published"}) as calendar_run:
            with patch("backend.tv_news_collect.run") as category_collect:
                self.assertEqual(job.main(), 0)
        calendar_run.assert_called_once()
        category_collect.assert_not_called()


class FedOwnNewsKeepTests(unittest.TestCase):
    def test_fed_two_sentence_news_kept_24_hours_like_other_categories(self):
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        state = {"news": [
            {"id": "fed-nine-days", "category": "연준",
             "article_format": "fed_two_sentence_summary",
             "published_at": (now - dt.timedelta(days=9)).isoformat()},
            {"id": "old-indicator", "category": "지표",
             "published_at": (now - dt.timedelta(days=4)).isoformat()},
            {"id": "recent-indicator", "category": "지표",
             "published_at": (now - dt.timedelta(days=1)).isoformat()},
            {"id": "fed-too-old", "category": "연준",
             "article_format": "fed_two_sentence_summary",
             "published_at": (now - dt.timedelta(days=15)).isoformat()},
        ]}
        uploads = []
        job.add_news(state, [], now, lambda payload, key: uploads.append(payload))
        ids = [row["id"] for row in state["news"]]
        self.assertNotIn("fed-nine-days", ids)
        self.assertNotIn("old-indicator", ids)
        self.assertIn("recent-indicator", ids)
        self.assertNotIn("fed-too-old", ids)
        self.assertEqual(uploads[-1]["items"], state["news"])

    def test_fed_publication_upserts_existing_stable_id_without_duplicate(self):
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        published = (now - dt.timedelta(hours=9)).isoformat()
        state = {"news": [
            {"id": "fed-bowman-id", "source": "개미지티피", "category": "연준",
             "article_format": "fed_two_sentence_summary", "published_at": published,
             "summary": "기존 두 문장", "keyword": "기존 키워드"},
            {"id": "keep-indicator", "category": "지표",
             "published_at": (now - dt.timedelta(days=1)).isoformat()},
        ]}
        fresh = [{"id": "fed-bowman-id", "source": "개미지티피", "category": "연준",
                  "article_format": "fed_two_sentence_summary", "published_at": now.isoformat(),
                  "summary": "수정한 두 문장", "keyword": "연준 감독 체계"}]
        uploads = []
        job.add_news(state, fresh, now, lambda payload, key: uploads.append(payload))
        rows = [row for row in state["news"] if row["id"] == "fed-bowman-id"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["summary"], "수정한 두 문장")
        self.assertEqual(rows[0]["keyword"], "연준 감독 체계")
        self.assertEqual(rows[0]["published_at"], published)
        self.assertIn("keep-indicator", [row["id"] for row in state["news"]])
        self.assertEqual(uploads[-1]["items"], state["news"])


if __name__ == "__main__":
    unittest.main()


class OwnNewsKeepTests(unittest.TestCase):
    def test_analyst_flood_never_pushes_out_earnings(self):
        now = dt.datetime(2026, 12, 4, 12, 0, tzinfo=dt.timezone.utc)
        state = {"news": [{"id": "earn", "category": "실적", "title": "실적",
                           "published_at": (now - dt.timedelta(days=1)).isoformat()},
                          {"id": "old", "category": "지표", "title": "오래됨",
                           "published_at": (now - dt.timedelta(days=4)).isoformat()}]}
        flood = [{"id": "a%d" % i, "category": "투자의견", "title": "x",
                  "published_at": (now - dt.timedelta(minutes=i)).isoformat()} for i in range(300)]
        uploads = []
        job.add_news(state, flood, now, lambda payload, key: uploads.append(payload))
        ids = [n["id"] for n in state["news"]]
        self.assertIn("earn", ids)
        self.assertNotIn("old", ids)
        self.assertEqual(sum(1 for n in state["news"] if n["category"] == "투자의견"), job.ANALYST_KEEP)
        self.assertEqual(ids[0], "a0")
        self.assertEqual(uploads[-1]["items"], state["news"])

 
class AnalystTop100Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state.json"
        self.ranking = Path(self.tmp.name) / "ranking.json"
        self.uploads = []
        self.calls = []
        self.now = NOW
        self.write_ranking("NVDA")
        job.write_state({"day": NOW.astimezone(job.KST).date().isoformat(),
                         "fetched_at": NOW.isoformat(), "earnings_fetched_at": NOW.isoformat(),
                         "corp_fetched_at": NOW.isoformat(), "analyst_fetched_at": (NOW-dt.timedelta(hours=2)).isoformat(),
                         "news": [self.old("keep", "NVDA"), self.old("drop", "HPE"),
                                  {"id":"earn","category":"실적","tickers":["HPE"],"published_at":NOW.isoformat(),"title":"실적"}]}, self.state)

    def old(self, key, ticker):
        return {"id":key,"category":"투자의견","tickers":[ticker],"published_at":NOW.isoformat(),"title":"투자의견"}

    def write_ranking(self, ticker):
        rows = [{"rank":i,"symbol": "S%d" % i} for i in range(1,100)] + [{"rank":100,"symbol":ticker}]
        self.ranking.write_text(json.dumps({"source":"kiwoom","market":"US","rank_type":"trading_value","items":rows}))

    def fetch(self):
        self.calls.append(True)
        def item(ticker, name):
            return {"id":"new-"+ticker,"provider":{"id":"tradingview"},"title":"Needham, "+name+" 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향",
                    "relatedSymbols":[{"symbol":"NASDAQ:"+ticker}],"published":int(self.now.timestamp())}
        return [item("NVDA","엔비디아"),item("HPE","HPE")]

    def run_job(self):
        return job.run(self.now, fetcher=lambda n: [], earnings_fetcher=lambda n, symbols=None: [],
                       analyst_fetcher=self.fetch, analyst_top100_path=self.ranking,
                       translate_names=lambda names:names, state_path=self.state,
                       upload=lambda payload,key:self.uploads.append((key,payload)),
                       fed_calendar_fetcher=lambda _now: [])

    def test_filter_new_and_existing_only_analyst_and_refresh_rank(self):
        self.run_job()
        rows = job.read_state(self.state)["news"]
        self.assertEqual(len(self.calls),1)
        self.assertEqual([r["tickers"] for r in rows if r["category"]=="투자의견"], [["NVDA"],["NVDA"]])
        self.assertNotIn("drop",[r["id"] for r in rows])
        self.assertEqual(next(r for r in rows if r["id"]=="earn"),{"id":"earn","category":"실적","tickers":["HPE"],"published_at":NOW.isoformat(),"title":"실적"})
        self.write_ranking("HPE")
        self.now += dt.timedelta(minutes=1)
        self.run_job()
        self.assertEqual(len(self.calls),1, "rank changes must not trigger an extra TradingView call")
        self.assertEqual([r["id"] for r in job.read_state(self.state)["news"]],["earn"])

    def test_missing_or_incomplete_ranking_skips_analyst_without_deleting_saved_news(self):
        self.ranking.unlink()
        before=job.read_state(self.state)["news"]
        self.run_job()
        self.assertEqual(self.calls,[])
        self.assertEqual(job.read_state(self.state)["news"],before)
        self.ranking.write_text('{"source":"kiwoom","market":"US","rank_type":"trading_value","items":[]}')
        self.assertIsNone(job.analyst_top100_symbols(self.ranking))
        self.run_job()
        self.assertEqual(self.calls,[])
        self.assertEqual(job.read_state(self.state)["news"],before)


class ScheduleNewsPruneTest(unittest.TestCase):
    """Owner 2026-12-18: a 일정 row goes away when its result arrives, or when checking ends."""

    def setUp(self):
        self.reminded_at = dt.datetime(2026, 12, 4, 12, 40, tzinfo=dt.timezone.utc)
        self.state = {
            "items": [{"id": "nfp", "time": "2026-12-04T13:30:00Z", "title": "비농업 고용", "actual": None},
                      {"id": "ism", "time": "2026-12-04T13:35:00Z", "title": "ISM 서비스업 PMI", "actual": None}],
            "earnings": [{"id": "er:CRWD", "kind": "earnings", "title": "크라우드스트라이크",
                          "time": "2026-12-04T13:05:00Z", "session": "after", "eps_actual": None,
                          "ticker": "CRWD"}],
        }
        self.state["news"] = job.upcoming_news(self.state, self.reminded_at) + [
            {"id": "a" * 16, "source": "개미지티피", "category": "지표", "title": "다른 뉴스",
             "published_at": self.reminded_at.isoformat()}]
        self.uploads = []

    def prune(self, now):
        return job.prune_schedule_news(self.state, now, lambda payload, key: self.uploads.append((key, payload)))

    def titles(self):
        return [row["title"] for row in self.state["news"]]

    def test_rows_stay_until_a_result_arrives(self):
        self.assertEqual(len(self.state["news"]), 4)
        self.assertEqual(self.prune(self.reminded_at + dt.timedelta(minutes=55)), 0)
        self.assertEqual(self.uploads, [])

    def test_indicator_and_earnings_rows_go_when_their_results_arrive(self):
        self.state["items"][0]["actual"] = "12만"
        self.state["earnings"][0]["eps_actual"] = "0.41"
        self.assertEqual(self.prune(self.reminded_at + dt.timedelta(minutes=55)), 2)
        self.assertEqual(len(self.state["news"]), 2)
        self.assertTrue(any("ISM" in title for title in self.titles()))
        self.assertIn("다른 뉴스", self.titles())
        key, payload = self.uploads[-1]
        self.assertEqual(key, job.NEWS_KEY)
        self.assertEqual(payload["items"], self.state["news"])

    def test_rows_without_a_result_go_three_hours_after_the_release(self):
        self.assertEqual(self.prune(dt.datetime(2026, 12, 4, 16, 4, tzinfo=dt.timezone.utc)), 0)
        self.assertEqual(self.prune(dt.datetime(2026, 12, 4, 16, 5, tzinfo=dt.timezone.utc)), 1)    # CRWD + 3h
        self.assertEqual(self.prune(dt.datetime(2026, 12, 4, 16, 30, tzinfo=dt.timezone.utc)), 1)   # NFP + 3h
        self.assertEqual(len(self.state["news"]), 2)
        self.assertEqual(self.prune(dt.datetime(2026, 12, 4, 16, 34, tzinfo=dt.timezone.utc)), 0)
        self.assertEqual(self.prune(dt.datetime(2026, 12, 4, 16, 35, tzinfo=dt.timezone.utc)), 1)
        self.assertEqual(self.titles(), ["다른 뉴스"])

    def test_rows_written_before_event_id_are_matched_by_their_id(self):
        for row in self.state["news"]:
            row.pop("event_id", None)
        self.state["items"][0]["actual"] = "12만"
        self.assertEqual(self.prune(self.reminded_at + dt.timedelta(minutes=55)), 1)
        self.assertFalse(any("비농업" in title for title in self.titles()))

    def test_tbd_earnings_row_stays_through_the_release_hours_window(self):
        tbd = {"id": "er:ORCL:2026-12-14", "kind": "earnings", "title": "오라클", "time": "2026-12-14T12:00:00Z",
               "session": "after", "time_tbd": True, "eps_actual": None, "ticker": "ORCL"}
        state = {"earnings": [tbd]}
        state["news"] = job.upcoming_news(state, dt.datetime(2026, 12, 14, 11, 30, tzinfo=dt.timezone.utc))
        prune = lambda now: job.prune_schedule_news(state, now, lambda payload, key: None)
        # 장 후 window on the New York date ends 19:00 New York = 00:00 UTC.
        self.assertEqual(prune(dt.datetime(2026, 12, 14, 23, 59, tzinfo=dt.timezone.utc)), 0)
        self.assertEqual(prune(dt.datetime(2026, 12, 15, 0, 0, tzinfo=dt.timezone.utc)), 1)

    def test_run_removes_the_row_in_the_same_tick_as_the_result_news(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state_path = Path(tmp.name) / "state.json"
        now = dt.datetime(2026, 12, 4, 13, 30, tzinfo=dt.timezone.utc)
        event_time = now.isoformat().replace("+00:00", "Z")
        items = [job.build([row("Non Farm Payrolls", event_time, 1, None, 90, 70, "K")], {})[0]]
        reminder = job.upcoming_news({"items": items}, now - dt.timedelta(minutes=50))
        self.assertEqual(len(reminder), 1)
        job.write_state({
            "day": now.astimezone(job.KST).date().isoformat(), "requests": 0,
            "fetched_at": (now - dt.timedelta(minutes=10)).isoformat(),
            "earnings_fetched_at": now.isoformat(), "analyst_fetched_at": now.isoformat(),
            "corp_fetched_at": now.isoformat(), "items": items, "earnings": [], "news": reminder,
            "reminded": [items[0]["id"]],
        }, state_path)
        uploads = []
        job.run(now, fetcher=lambda _now: [row("Non Farm Payrolls", event_time, 1, 120, 90, 70, "K")],
                earnings_fetcher=lambda _now, symbols=None: [], analyst_fetcher=lambda: [],
                translate_names=lambda names: names, state_path=state_path,
                upload=lambda payload, key: uploads.append((key, payload)), fed_calendar_fetcher=lambda _now: [])
        final = [payload for key, payload in uploads if key == job.NEWS_KEY][-1]["items"]
        self.assertEqual([item["category"] for item in final], ["지표"])

    def test_run_drops_dividend_rows_already_in_the_schedule_and_keeps_ipo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state_path = Path(tmp.name) / "state.json"
        now = dt.datetime(2026, 12, 4, 13, 30, tzinfo=dt.timezone.utc)
        corp = [{"id": "dv:AVGO:1", "kind": "dividend", "title": "브로드컴 배당", "time": "2026-12-21T11:59:00Z"},
                {"id": "ipo:X", "kind": "ipo", "title": "X 상장", "time": "2026-12-22T14:00:00Z"}]
        job.write_state({
            "day": now.astimezone(job.KST).date().isoformat(), "requests": 0,
            "fetched_at": now.isoformat(), "earnings_fetched_at": now.isoformat(),
            "analyst_fetched_at": now.isoformat(), "corp_fetched_at": now.isoformat(),
            "items": [], "earnings": [], "corp": corp,
        }, state_path)
        uploads = []
        job.run(now, fetcher=lambda _now: [], earnings_fetcher=lambda _now, symbols=None: [],
                analyst_fetcher=lambda: [], translate_names=lambda names: names, state_path=state_path,
                upload=lambda payload, key: uploads.append((key, payload)), fed_calendar_fetcher=lambda _now: [])
        schedule = [payload for key, payload in uploads if key == job.OBJECT_KEY][-1]["items"]
        self.assertEqual([item["id"] for item in schedule if item.get("id") in {"dv:AVGO:1", "ipo:X"}], ["ipo:X"])
        self.assertEqual([row["id"] for row in job.read_state(state_path)["corp"]], ["ipo:X"])


class NewsImpactTests(unittest.TestCase):
    def test_indicator_impact_uses_actual_forecast_and_does_not_guess(self):
        def item(en, a, f):
            return {"en": en, "raw":{"actual":a,"forecast":f}}
        self.assertIn("하락 압력", job.indicator_impact(item("EIA Crude Oil Stocks Change",496,-45)))
        self.assertIn("상승 압력", job.indicator_impact(item("EIA Crude Oil Stocks Change",-10,20)))
        self.assertIn("확장 기준선인 50을 웃돌지만", job.indicator_impact(item("Chicago PMI",53.9,56)))
        self.assertIn("긴축 장기화", job.indicator_impact(item("Inflation Rate YoY",3,2)))
        self.assertIn("금리 인상 부담을 완화", job.indicator_impact(item("Core PCE Price Index MoM",0.1,0.2)))
        self.assertIn("고용 둔화", job.indicator_impact(item("Initial Jobless Claims",21,20)))
        self.assertEqual(job.indicator_impact(item("Inflation Rate YoY",2,2)), "")
        self.assertEqual(job.indicator_impact(item("Inflation Rate YoY",2,None)), "")
        self.assertEqual(job.indicator_impact(item("Inflation Rate YoY",float("nan"),2)), "")
        self.assertEqual(job.indicator_impact(item("Unsupported Indicator",3,2)), "")
        self.assertIn("엇갈려", job.indicator_impact({"en":"Inflation Rate MoM","periods":[item("Inflation Rate MoM",0.3,0.2),item("Inflation Rate YoY",2,3)]}))
    def test_earnings_do_not_invent_a_direction_when_mixed_or_unknown(self):
        self.assertIn("긍정적인", job.earnings_impact({"eps_actual":1.2,"eps_forecast":1}))
        self.assertIn("부정적인", job.earnings_impact({"revenue":80,"revenue_forecast":100}))
        self.assertIn("엇갈린다", job.earnings_impact({"eps_actual":1.2,"eps_forecast":1,"revenue":80,"revenue_forecast":100}))
        self.assertEqual(job.earnings_impact({"eps_actual":1.2}), "")
        self.assertEqual(job.earnings_impact({"eps_actual":1.2,"eps_forecast":1.2}), "")
    def test_raw_release_and_earnings_keep_the_existing_title(self):
        row={"id":"oil","time":NOW.isoformat(),"title":"EIA 원유재고","en":"EIA Crude Oil Stocks Change","raw":{"actual":496,"forecast":-45,"previous":82.8}}
        article=job.release_news(row, NOW)
        self.assertEqual(article["title"],job.release_body("미국 EIA 원유재고",row["raw"],"496","-45","82.8"))
        self.assertIn("하락 압력",article["market_impact"])
        earnings={"id":"earn","time":NOW.isoformat(),"title":"테스트","eps_actual":2,"eps_forecast":1}
        article=job.earnings_news(earnings,NOW)
        self.assertEqual(article["title"],job.earnings_body(earnings))
        self.assertIn("긍정적인",article["market_impact"])
