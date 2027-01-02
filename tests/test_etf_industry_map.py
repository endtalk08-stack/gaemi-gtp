import asyncio
import json
import time
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from backend.providers import kiwoom_us_industries as industries
from backend import kiwoom_us_top20_api as api
from backend.kiwoom_us_live_prices import (
    _industry_only_symbols, _kiwoom_fe_symbol, _parse_price_event, _register_fe,
)


class EtfIndustryMapTests(unittest.TestCase):
    def test_berkshire_b_subscription_uses_case_sensitive_kiwoom_code(self):
        class FakeWebSocket:
            def __init__(self):
                self.sent = None

            async def send(self, payload):
                self.sent = json.loads(payload)

            async def recv(self):
                return json.dumps({"trnm": "REG", "return_code": "0"})

        ws = FakeWebSocket()
        registered = asyncio.run(_register_fe(
            ws, "3", {"BRKB": "NY", "AAPL": "ND"}, refresh="0"
        ))
        self.assertTrue(registered)
        self.assertEqual(
            ws.sent["data"][0]["item"],
            [{"jmcode": "BRKb", "stex_tp": "NY"},
             {"jmcode": "AAPL", "stex_tp": "ND"}],
        )
        self.assertEqual(_kiwoom_fe_symbol("BRKA", "NY"), "BRKA")
        self.assertEqual(_kiwoom_fe_symbol("BRKB", "ND"), "BRKB")

        event = {"trnm": "REAL", "data": [{
            "type": "FE", "item": "BRKb",
            "values": {"10": "576.88", "12": "-0.87", "17": "580.00", "18": "575.00"},
        }]}
        parsed = _parse_price_event(event, {"BRKB": "NY"})
        self.assertEqual(parsed["BRKB"], (576.88, -0.87, 580.0, 575.0))

    def test_featured_identity_accepts_case_sensitive_kiwoom_symbol(self):
        identity = api._featured_identity(
            {"symbol": "BRKb", "exchange": "NY", "name": "버크셔 해서웨이 B"},
            "BRKB", "NY",
        )
        self.assertEqual(identity, {
            "symbol": "BRKB", "exchange": "NY", "name": "버크셔 해서웨이 B",
        })

    def test_lng_fe_price_is_accepted_without_a_percentage(self):
        event = {"trnm": "REAL", "data": [{
            "type": "FE", "item": "LNG",
            "values": {"10": "245.75", "12": ""},
        }]}
        self.assertEqual(
            _parse_price_event(event, {"LNG": "NY"}),
            {"LNG": (245.75, None, None, None)},
        )

    def test_targeted_quote_fallback_uses_exact_kiwoom_codes(self):
        api._TARGETED_LIVE_QUOTES.clear()
        calls = []
        prices = {"HD": "390.25", "CIEN": "265.50", "BRKb": "577.75", "LNG": "245.75"}

        def read(api_id, body):
            calls.append((api_id, dict(body)))
            code = body["stk_cd"]
            return {
                "stk_cd": code, "stex_tp": "NY",
                "cur_prc": prices[code], "flu_rt": "0.45",
            }

        with (
            patch.object(industries, "_call_once", side_effect=read),
            patch.object(api, "_validated_snapshot_change", return_value=(0.4, "2026-12-08")),
            patch.object(api, "_INDUSTRY_SYMBOLS", frozenset(api._TARGETED_LIVE_STOCKS)),
            patch.object(api, "_TOP20_SYMBOLS", frozenset({"BRKB"})),
            patch.dict(api._INDUSTRY_QUOTES, {}, clear=True),
            patch.dict(api._TOP20_QUOTES, {}, clear=True),
        ):
            self.assertEqual(api._refresh_targeted_live_quotes(force=True), 4)

            self.assertEqual(
                calls,
                [
                    ("usa20100", {"stex_tp": "NY", "stk_cd": "HD"}),
                    ("usa20100", {"stex_tp": "NY", "stk_cd": "CIEN"}),
                    ("usa20100", {"stex_tp": "NY", "stk_cd": "BRKb"}),
                    ("usa20100", {"stex_tp": "NY", "stk_cd": "LNG"}),
                ],
            )
            for symbol, expected_price in (("HD", 390.25), ("CIEN", 265.50), ("BRKB", 577.75), ("LNG", 245.75)):
                quote = api._targeted_live_quote(symbol)
                self.assertEqual(quote["price"], expected_price)
                self.assertEqual(quote["change_pct"], 0.4)
                self.assertEqual(quote["source"], "kiwoom:rest")
                self.assertEqual(api._INDUSTRY_QUOTES[symbol]["price"], expected_price)
                self.assertEqual(api._INDUSTRY_QUOTES[symbol]["source"], "kiwoom:rest")
            self.assertEqual(api._TOP20_QUOTES["BRKB"]["price"], 577.75)
        api._TARGETED_LIVE_QUOTES.clear()

    def test_lng_fallback_keeps_price_when_change_is_missing_only_for_lng(self):
        api._TARGETED_LIVE_QUOTES.clear()
        calls = []

        def read(api_id, body):
            calls.append((api_id, dict(body)))
            return {
                "stk_cd": body["stk_cd"], "stex_tp": "NY",
                "cur_prc": "245.75", "flu_rt": None,
            }

        with (
            patch.object(api, "_TARGETED_LIVE_STOCKS", {"LNG": "NY", "HD": "NY"}),
            patch.object(industries, "_call_once", side_effect=read),
            patch.object(api, "_validated_snapshot_change", return_value=(None, None)),
            patch.object(api, "_INDUSTRY_SYMBOLS", frozenset({"LNG", "HD"})),
            patch.object(api, "_TOP20_SYMBOLS", frozenset()),
            patch.dict(api._INDUSTRY_QUOTES, {}, clear=True),
            patch.dict(api._TOP20_QUOTES, {}, clear=True),
        ):
            self.assertEqual(api._refresh_targeted_live_quotes(force=True), 1)
            self.assertEqual([body["stk_cd"] for _, body in calls], ["LNG", "HD"])
            lng = api._targeted_live_quote("LNG")
            self.assertEqual(lng["price"], 245.75)
            self.assertIsNone(lng["change_pct"])
            self.assertEqual(api._INDUSTRY_QUOTES["LNG"]["price"], 245.75)
            self.assertNotIn("HD", api._INDUSTRY_QUOTES)

        api._TARGETED_LIVE_QUOTES.clear()

    def test_cached_targeted_quote_is_published_after_membership_initializes(self):
        api._TARGETED_LIVE_QUOTES.clear()
        cached = {
            "symbol": "BRKB", "exchange": "NY", "price": 390.25,
            "change_pct": 0.4, "received_at_ms": int(time.time() * 1000),
            "stale": False, "source": "kiwoom:rest",
        }
        api._TARGETED_LIVE_QUOTES["BRKB"] = dict(cached)

        with (
            patch.object(api, "_open_us_session", return_value=True),
            patch.object(api, "_TARGETED_LIVE_STOCKS", {"BRKB": "NY"}),
            patch.object(api, "_INDUSTRY_SYMBOLS", frozenset({"BRKB"})),
            patch.object(api, "_TOP20_SYMBOLS", frozenset()),
            patch.dict(api._INDUSTRY_QUOTES, {}, clear=True),
            patch.dict(api._TOP20_QUOTES, {}, clear=True),
            patch.object(industries, "_call_once") as read,
        ):
            self.assertEqual(api._refresh_targeted_live_quotes(), 0)
            read.assert_not_called()
            self.assertEqual(api._INDUSTRY_QUOTES["BRKB"], cached)

        api._TARGETED_LIVE_QUOTES.clear()

    def test_removed_map_stock_does_not_trigger_or_publish_targeted_quote(self):
        with (patch.object(api,"_open_us_session",return_value=True),
              patch.object(api,"_TARGETED_LIVE_STOCKS",{"HD":"NY","LNG":"NY","CIEN":"NY"}),
              patch.object(api,"_INDUSTRY_SYMBOLS",frozenset()),
              patch.object(api,"_TOP20_SYMBOLS",frozenset()),
              patch.object(industries,"_call_once") as read):
            self.assertEqual(api._refresh_targeted_live_quotes(),0)
            read.assert_not_called()

    def test_lng_websocket_price_is_copied_to_featured_energy_slot(self):
        from datetime import date
        from backend import us_quote_change

        now_ms = int(time.time() * 1000)
        session_key = date.today().isoformat()
        source = {"items": [{
            "key": "energy", "name": "에너지",
            "stocks": [{"symbol": "LNG", "exchange": "NY", "name": "셰니어 에너지"}],
        }]}
        featured = {"energy": [
            {"symbol": "LNG", "exchange": "NY", "name": "셰니어 에너지"},
        ]}
        quote = {
            "symbol": "LNG", "exchange": "NY", "price": 245.75,
            "change_pct": None, "kiwoom_change_pct": None,
            "reference_close_session": session_key,
            "received_at_ms": now_ms, "stale": False,
            "source": "kiwoom:websocket",
        }
        with (
            patch.object(api, "_US_PRESENTATION", None),
            patch.object(api, "_get_us_industry_map", return_value=source),
            patch.object(api, "_get_us_industry_etf_quotes", return_value=[]),
            patch.object(api, "_get_daily_value_picks", return_value={}),
            patch.object(api, "_get_featured_stock_rows", return_value=featured),
            patch.object(industries, "fetch_us_bitcoin_related_stocks", return_value=[]),
            patch.object(us_quote_change, "_session_open", return_value=True),
            patch.object(us_quote_change, "_target", return_value=(date.today(), None)),
            patch.object(us_quote_change, "validated_change", return_value=(None, None)),
            patch.dict(api._INDUSTRY_QUOTES, {"LNG": quote}, clear=True),
            patch.dict(api._TOP20_QUOTES, {}, clear=True),
        ):
            result = api._get_us_industry_map_with_stocks("heatmap")
        energy = next(row for row in result["items"] if row["key"] == "energy")
        self.assertEqual(energy["featured_stocks"][0]["price"], 245.75)
        self.assertEqual(energy["featured_stocks"][0]["source"], "kiwoom:websocket")
        self.assertIsNone(energy["featured_stocks"][0]["change_pct"])

    def test_initial_heatmap_uses_validated_rate_when_store_rate_is_pending(self):
        from datetime import date
        from backend import us_quote_change
        session_key = date.today().isoformat()
        now_ms = int(time.time() * 1000)
        source_stock = {"symbol": "LRCX", "exchange": "NY", "name": "램리서치"}
        featured_stock = dict(source_stock)
        quote = {
            "symbol": "LRCX", "exchange": "NY", "price": 120.0,
            "change_pct": None, "reference_close_date": None,
            "reference_close_session": session_key,
            "received_at_ms": now_ms, "stale": False,
            "source": "kiwoom:websocket",
        }
        source = {"items": [{
            "key": "semiconductors", "name": "반도체", "stocks": [source_stock],
        }]}
        featured = {"semiconductors": [featured_stock]}
        with (
            patch.object(api, "_US_PRESENTATION", None),
            patch.object(api, "_get_us_industry_map", return_value=source),
            patch.object(api, "_get_us_industry_etf_quotes", return_value=[]),
            patch.object(api, "_get_daily_value_picks", return_value={}),
            patch.object(api, "_get_featured_stock_rows", return_value=featured),
            patch.object(industries, "fetch_us_bitcoin_related_stocks", return_value=[]),
            patch.object(us_quote_change, "_session_open", return_value=True),
            patch.object(us_quote_change, "_target", return_value=(date.today(), None)),
            patch.object(us_quote_change, "validated_change", return_value=(2.5, session_key)),
            patch.object(api, "_us_close_get", return_value=None),
            patch.dict(api._INDUSTRY_QUOTES, {"LRCX": quote}, clear=True),
            patch.dict(api._TOP20_QUOTES, {}, clear=True),
        ):
            result = api._get_us_industry_map_with_stocks("heatmap")
        row = next(item for item in result["items"] if item["key"] == "semiconductors")
        self.assertEqual(row["stocks"][0]["price"], 120.0)
        self.assertEqual(row["stocks"][0]["change_pct"], 2.5)
        self.assertEqual(row["featured_stocks"][0]["change_pct"], 2.5)
        self.assertEqual(row["featured_stocks"][0]["reference_close_date"], session_key)

    def test_heatmap_overlaps_independent_stock_reads_and_keeps_order(self):
        barrier = threading.Barrier(3)
        source = {"items": [{"key": key, "codes": [key]} for key in ("one", "two", "three")]}
        api._US_INDUSTRY_STOCK_CACHE.clear()

        def fetch(codes, sort, *, limit):
            barrier.wait(timeout=2)
            return {"items": [{"name": codes[0], "symbol": codes[0], "market_cap_usd": 1}]}

        with patch.object(api, "_US_PRESENTATION", None), \
             patch.object(api, "_get_us_industry_map", return_value=source), \
             patch.object(industries, "fetch_us_industry_stocks", side_effect=fetch) as calls, \
             patch.object(industries, "fetch_us_bitcoin_related_stocks", return_value=[]), \
             patch.object(api, "_get_us_industry_etf_quotes", return_value=[]):
            result = api._get_us_industry_map_with_stocks("heatmap")
        self.assertEqual([item["key"] for item in result["items"][:3]], ["one", "two", "three"])
        self.assertEqual(calls.call_count, 3)

    def test_same_sector_concurrent_reads_share_one_kiwoom_call(self):
        source = {"items": [{"key": "one", "codes": ["one"]}]}
        api._US_INDUSTRY_STOCK_CACHE.clear()
        entered = threading.Event()
        release = threading.Event()

        def read(_codes, _sort, *, limit):
            entered.set()
            self.assertTrue(release.wait(timeout=2))
            return {"items": [{"symbol": "ONE"}]}

        with patch.object(industries, "fetch_us_industry_stocks", side_effect=read) as calls:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(api._get_us_industry_stocks, "one", sector_map=source)
                self.assertTrue(entered.wait(timeout=2))
                second = pool.submit(api._get_us_industry_stocks, "one", sector_map=source)
                release.set()
                results = [first.result(), second.result()]
        self.assertEqual(calls.call_count, 1)
        self.assertTrue(all(result["items"] for result in results))

    def test_heatmap_overlaps_etf_bitcoin_and_sector_reads(self):
        barrier = threading.Barrier(3)
        source = {"items": [{"key": "one", "codes": ["one"]}]}
        api._US_INDUSTRY_STOCK_CACHE.clear()

        def sector(*_args, **_kwargs):
            barrier.wait(timeout=2)
            return {"items": []}

        def etf():
            barrier.wait(timeout=2)
            return []

        def bitcoin():
            barrier.wait(timeout=2)
            return []

        with patch.object(api, "_US_PRESENTATION", None), \
             patch.object(api, "_get_us_industry_map", return_value=source), \
             patch.object(industries, "fetch_us_industry_stocks", side_effect=sector), \
             patch.object(industries, "fetch_us_bitcoin_related_stocks", side_effect=bitcoin), \
             patch.object(api, "_get_us_industry_etf_quotes", side_effect=etf):
            result = api._get_us_industry_map_with_stocks("heatmap")
        self.assertEqual(result["items"][0]["key"], "one")

    def test_anthropic_requires_verified_kiwoom_ticker_and_market_cap(self):
        record = {"stk_cd": "ANT", "stex_tp": "ND", "mac": "1200000",
                  "cur_prc": "90", "flu_rt": "2.5"}
        with patch.object(industries, "_call", return_value=record) as call:
            stock = industries.fetch_us_anthropic_stock(token="test")
        self.assertEqual((stock["symbol"], stock["change_pct"]), ("ANT", 2.5))
        call.assert_called_once_with("usa20100", {"stex_tp": "ND", "stk_cd": "ANT"}, token="test")
        with patch.object(industries, "_call", return_value={**record, "stk_cd": "OTHER"}):
            self.assertIsNone(industries.fetch_us_anthropic_stock(token="test"))

    def test_share_classes_take_one_market_cap_slot_and_refill_third(self):
        records = [
            {"stk_cd": "GOOG", "stk_nm": "알파벳 Class C", "stk_enm": "Alphabet Inc Class C", "stex_tp": "2", "mac": "900"},
            {"stk_cd": "GOOGL", "stk_nm": "알파벳 Class A", "stk_enm": "Alphabet Inc Class A", "stex_tp": "2", "mac": "850"},
            {"stk_cd": "META", "stk_nm": "메타", "stk_enm": "Meta Platforms", "stex_tp": "2", "mac": "800"},
            {"stk_cd": "NFLX", "stk_nm": "넷플릭스", "stk_enm": "Netflix", "stex_tp": "2", "mac": "700"},
        ]
        with patch.object(industries, "_call", return_value={"result_list": records}):
            rows = industries.fetch_us_industry_stocks("370", token="test", limit=3)["items"]
        self.assertEqual([row["symbol"] for row in rows], ["GOOG", "META", "NFLX"])
        self.assertEqual([row["rank"] for row in rows], [1, 2, 3])
        self.assertEqual(industries._issuer_key("BRK.A", "Berkshire Hathaway A", ""),
                         industries._issuer_key("BRK.B", "Berkshire Hathaway B", ""))

    def test_featured_membership_reuses_existing_rows_and_rank_identity_only(self):
        api._FEATURED_IDENTITIES.clear()
        api._FEATURED_RETRY_AT.clear()
        api._US_INDUSTRY_STOCK_CACHE.clear()
        wanted = {s: e for group in api._FEATURED_INDUSTRY_STOCKS.values()
                  for s, e in group.items()}
        rows = {s: {"symbol": s, "name": s, "exchange": e, "price": 100.0}
                for s, e in wanted.items()}
        original = [{"key": "semiconductors", "stocks": [rows[s] for s in ("NVDA", "MU", "AVGO")]},
                    {"key": "software", "stocks": [rows[s] for s in ("MSFT", "ORCL", "ANT")]},
                    {"key": "it_hardware", "stocks": [rows["AAPL"]]}]
        existing = {x["symbol"] for sector in original for x in sector["stocks"]}
        rank = {s: row for s, row in rows.items() if s not in existing and s != "IREN"}
        rank["UNRELATED"] = {"symbol": "UNRELATED", "exchange": "ND", "name": "Other"}
        self.assertEqual(len(wanted), 33)
        with patch.object(api, "_featured_rank_identities", return_value=rank), \
             patch.object(industries, "_call_once", return_value={
                 "stk_cd": "IREN", "stex_tp": "ND", "stk_nm": "아이렌"}) as lookup:
            partial = api._get_featured_stock_rows(original)
            self.assertEqual(sum(len(group) for group in partial.values()), 32)
            lookup.assert_not_called()
            complete = api._get_featured_stock_rows(original, resolve_missing=True)
            lookup.assert_called_once_with("usa20100", {"stex_tp": "ND", "stk_cd": "IREN"})
            self.assertEqual(set(x["symbol"] for group in complete.values() for x in group), set(wanted))
            self.assertIs(complete["semiconductors"][0], rows["NVDA"])
            self.assertNotIn("price", next(x for x in complete["semiconductors"] if x["symbol"] == "AMD"))
            self.assertEqual([x["symbol"] for x in original[0]["stocks"]], ["NVDA", "MU", "AVGO"])
        with patch.object(api, "_featured_rank_identities", return_value={}), \
             patch.object(industries, "_call_once") as lookup:
            cached = api._get_featured_stock_rows(original, resolve_missing=True)
            self.assertEqual(set(x["symbol"] for group in cached.values() for x in group), set(wanted))
            lookup.assert_not_called()

    def test_featured_union_matches_approved_membership_and_reuses_top20(self):
        from backend.providers.sector_map_registry import us_roster
        roster=us_roster()
        approved = {s: e for group in api._FEATURED_INDUSTRY_STOCKS.values() for s, e in group.items()}
        approved.update(api._FEATURED_INDUSTRY_STOCKS['bitcoin_related'])
        original = {"items": [
            {"key": key, "stocks": [{"symbol": "UNRELATED", "exchange": "ND"}],
             "featured_stocks": [{"symbol": s, "exchange": e}
                                 for s, e in wanted.items()]}
            for key, wanted in roster.items()
        ]}
        with patch.object(api, "_get_us_industry_map_with_stocks", return_value=original) as load, \
             patch.object(api, "_start_featured_cap_refresh") as caps:
            selected = api.get_us_industry_stock_symbols()
        load.assert_not_called()  # the registered universe no longer depends on a retired sector lookup
        caps.assert_called_once_with()
        self.assertEqual(selected, approved)
        self.assertEqual(len(selected), 33)
        self.assertTrue({'MSTR','COIN','IREN'} <= set(selected))
        self.assertFalse(set(selected) & {"RTX", "CAT", "LIN", "WELL", "NEE", "COP", "SCCO", "PLD", "NEM", "SO", "EQIX", "DUK", "HOOD"})
        self.assertNotIn("HD",selected)
        self.assertNotIn("CIEN",selected)
        self.assertNotIn("LNG",selected)
        self.assertNotIn("VRT",selected)
        self.assertEqual(selected["BRKB"], "NY")
        self.assertNotIn("CRM", selected)
        top20 = {"NVDA": "ND", "MSFT": "ND", "WMT": "ND", "GOOGL": "ND"}
        only = _industry_only_symbols(selected, top20)
        self.assertFalse(set(top20) & set(only))
        self.assertEqual(_industry_only_symbols(selected, {})["WMT"], "ND")

    def test_registered_heatmap_survives_legacy_provider_failure_without_invented_rates(self):
        from backend.providers.sector_map_registry import load_registry
        from backend import us_quote_change
        registry=load_registry()
        with (patch.object(api,"_REGISTERED_MAP_LEGACY_RETRY",0),
              patch.object(api,"_get_us_industry_map",side_effect=RuntimeError("provider_unavailable")) as catalog,
              patch.object(api,"_get_us_industry_etf_quotes",return_value=[]),
              patch.object(industries,"fetch_us_industry_stocks",side_effect=AssertionError('cap30 must not call legacy per-industry rankings')),
              patch.object(industries,"fetch_us_bitcoin_related_stocks",side_effect=AssertionError('cap30 must not query extra Bitcoin stocks')),
              patch.object(api,"_featured_rank_identities",return_value={}),
              patch.object(api,"_featured_caps",return_value={}),
              patch.object(api,"_us_close_get",return_value=None),
              patch.object(api,"_targeted_live_quote",return_value=None),
              patch.object(us_quote_change,"_session_open",return_value=False),
              patch.dict(api._INDUSTRY_QUOTES,{},clear=True),patch.dict(api._TOP20_QUOTES,{},clear=True)):
            result=api._get_us_industry_map_with_stocks("heatmap")
            second=api._get_us_industry_map_with_stocks("heatmap")
        catalog.assert_not_called()
        self.assertEqual(result["presentation_version"],"us-cap30-presentation-v1")
        self.assertEqual(sum(len(g["stocks"]) for g in result["presentation_groups"]),33)
        self.assertEqual(result["broad_sector_version"],"registered-11-sector-v2")
        self.assertEqual(len(result["broad_sectors"]),11)
        self.assertEqual([g["name"] for g in result["broad_sectors"]],[g["label"] for g in registry["groups"]])
        rows=[s for g in result["broad_sectors"] for s in g["stocks"]]
        self.assertEqual(len(rows),21)
        self.assertTrue(all(s["market_cap_source"]=="registered-selection" and s["change_pct"] is None for s in rows))
        self.assertEqual(len(second["broad_sectors"]),11)
        bitcoin=next(g for g in result['items'] if g['key']=='bitcoin_related')
        self.assertEqual([s['symbol'] for s in bitcoin['featured_stocks']],['MSTR','COIN','IREN'])
        self.assertTrue(all(s.get('change_pct') is None for s in bitcoin['featured_stocks']))

    def _fresh_caps_state(self):
        return patch.dict(api._FEATURED_CAPS, {"loaded": True, "day": None, "caps": {}, "done": set()})

    def test_featured_caps_read_all_50_once_per_pick_day_and_retry_only_failures(self):
        import tempfile as _tempfile
        from datetime import datetime as _dt, timezone as _tz
        from pathlib import Path as _Path
        wanted = api._featured_approved()
        calls = []
        def fetch(symbol, exchange):
            calls.append((symbol, exchange))
            return None if symbol == "BRKB" and len(calls) <= 33 else 1e9 + len(calls)
        day1 = _dt(2026, 12, 16, 1, 0, tzinfo=_tz.utc)   # 10:00 KST
        with _tempfile.TemporaryDirectory() as folder, self._fresh_caps_state():
            path = _Path(folder) / "caps.json"
            api._refresh_featured_caps(now=day1, fetch=fetch, path=path)
            self.assertEqual(len(calls), 33)
            self.assertEqual(set(calls), set(wanted.items()))
            caps = api._featured_caps(path)
            self.assertEqual(len(caps), 32)
            self.assertNotIn("BRKB", caps)
            api._refresh_featured_caps(now=day1, fetch=fetch, path=path)
            self.assertEqual(calls[33:], [("BRKB", "NY")])
            self.assertEqual(len(api._featured_caps(path)), 33)
            api._refresh_featured_caps(now=day1, fetch=fetch, path=path)
            self.assertEqual(len(calls), 34)
            saved = api._read_featured_caps(path)
            self.assertEqual(saved["day"], "2026-12-16")
            self.assertEqual(len(saved["caps"]), 33)
            # A restart reads the file instead of calling Kiwoom again.
            with patch.dict(api._FEATURED_CAPS, {"loaded": False, "day": None, "caps": {}, "done": set()}):
                api._refresh_featured_caps(now=day1, fetch=fetch, path=path)
                self.assertEqual(len(calls), 34)
                self.assertEqual(api._featured_caps(path), saved["caps"])
            # Next pick day reads all again; a failed read keeps yesterday's value.
            day2 = _dt(2026, 12, 17, 1, 0, tzinfo=_tz.utc)
            def failing(symbol, exchange):
                calls.append((symbol, exchange))
                if symbol == "NVDA":
                    raise RuntimeError("kiwoom down")
                return 5e9
            api._refresh_featured_caps(now=day2, fetch=failing, path=path)
            self.assertEqual(len(calls), 34 + 33)
            caps = api._featured_caps(path)
            self.assertEqual(caps["NVDA"], saved["caps"]["NVDA"])
            self.assertEqual(caps["AAPL"], 5e9)

    def test_featured_cap_refresh_runs_once_on_its_own_thread(self):
        started, release = threading.Event(), threading.Event()
        def slow():
            started.set()
            release.wait(5)
        with patch.object(api, "_refresh_featured_caps", side_effect=slow) as refresh:
            self.assertTrue(api._start_featured_cap_refresh())
            self.assertTrue(started.wait(5))
            self.assertFalse(api._start_featured_cap_refresh())
            release.set()
            for _ in range(100):
                if not api._FEATURED_CAP_THREAD["running"]:
                    break
                time.sleep(0.02)
            self.assertFalse(api._FEATURED_CAP_THREAD["running"])
        refresh.assert_called_once_with()

    def test_featured_cap_requires_matching_kiwoom_ticker_and_venue(self):
        record = {"stk_cd": "BRKb", "stex_tp": "NY", "mac": "1050000000"}
        with patch.object(industries, "_call_once", return_value=record) as call:
            self.assertEqual(api._fetch_featured_cap("BRKB", "NY"), 1050000000 * 1000)
        call.assert_called_once_with("usa20100", {"stex_tp": "NY", "stk_cd": "BRKb"})
        with patch.object(industries, "_call_once", return_value={**record, "stk_cd": "OTHER"}):
            self.assertIsNone(api._fetch_featured_cap("BRKB", "NY"))
        with patch.object(industries, "_call_once", return_value={**record, "stex_tp": "ND"}):
            self.assertIsNone(api._fetch_featured_cap("BRKB", "NY"))
        with patch.object(industries, "_call_once", return_value={**record, "mac": "0"}):
            self.assertIsNone(api._fetch_featured_cap("BRKB", "NY"))

    def test_featured_rows_carry_saved_cap_without_touching_candidate_rows(self):
        api._FEATURED_IDENTITIES.clear()
        api._US_INDUSTRY_STOCK_CACHE.clear()
        nvda = {"symbol": "NVDA", "name": "엔비디아", "exchange": "ND", "market_cap_usd": 1.0}
        original = [{"key": "semiconductors", "stocks": [nvda]}]
        rank = {"JPM": {"symbol": "JPM", "exchange": "NY", "name": "JP모건"}}
        caps = {"NVDA": 4.5e12, "JPM": 8.2e11}
        with patch.dict(api._FEATURED_CAPS, {"loaded": True, "day": "2026-12-16", "caps": caps, "done": set(caps)}), \
             patch.object(api, "_featured_rank_identities", return_value=rank), \
             patch.object(industries, "_call_once") as lookup:
            featured = api._get_featured_stock_rows(original)
        lookup.assert_not_called()
        self.assertEqual(featured["semiconductors"][0]["market_cap_usd"], 4.5e12)
        self.assertEqual(nvda["market_cap_usd"], 1.0)
        self.assertEqual(featured["finance"][0]["market_cap_usd"], 8.2e11)

    def test_featured_identity_rejects_wrong_exchange_and_ticker(self):
        self.assertIsNone(api._featured_identity({"symbol": "CRM", "exchange": "ND", "name": "CRM"}, "CRM", "NY"))
        self.assertIsNone(api._featured_identity({"symbol": "OTHER", "exchange": "NY", "name": "CRM"}, "CRM", "NY"))

    def test_shared_market_quotes_are_subscribed_once(self):
        self.assertEqual(_industry_only_symbols(
            {"QQQ": "ND", "NVDA": "ND", "XLU": "NA", "COIN": "ND"},
            {"NVDA": "ND", "COIN": "ND"}), {"XLU": "NA"})

    def test_six_sector_code_matches_use_kiwoom_names(self):
        official = [
            {"inds_cd": "910", "inds_nm": "전기", "inds_enm": "Electric Utilities"},
            {"inds_cd": "630", "inds_nm": "부동산", "inds_enm": "Real Estate"},
            {"inds_cd": "110", "inds_nm": "화학", "inds_enm": "Chemicals"},
            {"inds_cd": "710", "inds_nm": "반도체", "inds_enm": "Semiconductors"},
            {"inds_cd": "530", "inds_nm": "바이오", "inds_enm": "Biotechnology"},
        ]
        result = industries._build_us_industry_map(official, [], industries.INDUSTRY_GROUPS)
        by_key = {row["key"]: row["codes"] for row in result["items"]}
        self.assertEqual({key: by_key[key] for key in
                          ("utilities", "real_estate", "materials", "semiconductors", "biotech")},
                         {"utilities": ["910"], "real_estate": ["630"], "materials": ["110"],
                          "semiconductors": ["710"], "biotech": ["530"]})

    def test_etf_exchange_comes_from_official_list(self):
        industries._ETF_EXCHANGE_CACHE.clear()
        industries._ETF_EXCHANGE_CACHE_EXPIRES_AT = 0.0
        expected = {
            "IBIT": "ND", "SOXX": "ND", "XBI": "NY", "XLB": "NY",
            "XLC": "NY", "XLE": "NY", "XLF": "NY", "XLI": "NY",
            "XLK": "NY", "XLP": "NY", "XLRE": "NY", "XLU": "NY",
            "XLV": "NY", "XLY": "NY",
        }
        records = [
            {"stk_cd": symbol, "stex_tp": exchange, "etn": "N"}
            for symbol, exchange in expected.items()
        ]
        records.extend([
            {"stk_cd": "SOMEETN", "stex_tp": "NY", "etn": "Y"},
            # The obsolete field must not be treated as a Kiwoom ticker.
            {"code": "XLV", "stex_tp": "ND", "etn": "N"},
        ])
        with patch.object(industries, "_call", return_value={"list": records}) as call:
            actual = industries.fetch_us_etf_exchanges(token="test")
        self.assertEqual(actual, {symbol: exchange for symbol, exchange in expected.items()
                                  if symbol in industries.ETF_TICKERS})
        self.assertEqual(len(actual), 14)
        self.assertEqual(set(actual), set(industries.ETF_TICKERS))
        call.assert_called_once_with("usa10104", {"stex_tp": "%"}, token="test")
        with patch.object(industries, "_call", return_value={"list": records}) as second_call:
            subset = industries.fetch_us_etf_exchanges(token="test", tickers={"XLK", "SOXX"})
        self.assertEqual(subset, {"XLK": "NY", "SOXX": "ND"})
        # The first scan already walked Kiwoom's entire exchange listing; a
        # later lookup for a different subset must be served from that cache,
        # not trigger another expensive 40-page scan.
        second_call.assert_not_called()

    def test_etf_exchange_scan_result_is_cached_for_other_missing_subsets(self):
        # The expensive full-listing scan (up to 40 Kiwoom pages) must only
        # run once per day: a later call asking about a *different* missing
        # ticker than the one that triggered the first scan should still be
        # served from cache instead of re-scanning from scratch. This is the
        # fix for the "업종 로딩 10~20초" slowdown -- previously each missing
        # ETF re-triggered its own full scan.
        industries._ETF_EXCHANGE_CACHE.clear()
        industries._ETF_EXCHANGE_CACHE_EXPIRES_AT = 0.0
        records = [{"stk_cd": symbol, "stex_tp": "1", "etn": "N"}
                   for symbol in industries.ETF_TICKERS]
        with patch.object(industries, "_call", return_value={"list": records}) as call:
            first = industries.fetch_us_etf_exchanges(token="test", tickers={"XLY"})
            second = industries.fetch_us_etf_exchanges(token="test", tickers={"XLC"})
        self.assertEqual(first, {"XLY": "NY"})
        self.assertEqual(second, {"XLC": "NY"})
        call.assert_called_once_with("usa10104", {"stex_tp": "%"}, token="test")

    def test_map_and_widget_quotes_are_requested_separately(self):
        # SPY/DIA use their own widget path; the sector map never asks for them.
        api._US_INDUSTRY_ETF_CACHE.clear()
        api._ETF_QUOTES.clear()
        requested = []

        def quotes(*, symbols):
            requested.append(set(symbols))
            return [{"symbol": symbol, "price": 100.0, "exchange": "NY",
                     "received_at_ms": int(time.time() * 1000)} for symbol in symbols]

        with patch.object(industries, "fetch_us_etf_quotes", side_effect=quotes), \
             patch.object(api, "_validated_snapshot_change", return_value=(1.0, "2026-11-24")), \
             patch.object(api, "_us_close_get", return_value=None):
            industry = api._get_us_industry_etf_quotes()
        self.assertEqual({row["symbol"] for row in industry}, industries.ETF_TICKERS)
        self.assertTrue(requested and all(not ({"SPY", "DIA"} & batch) for batch in requested))
        self.assertTrue(callable(api._get_market_widget_quotes))

    def test_partial_etf_quotes_are_retried_soon_not_frozen_for_30_minutes(self):
        # ETFs missing from one Kiwoom snapshot must be retried within the
        # short per-symbol ETF TTL, never frozen for 30 minutes.
        api._US_INDUSTRY_ETF_CACHE.clear()
        api._ETF_QUOTES.clear()
        partial = industries.ETF_TICKERS - {"XLY", "XLC", "XLI", "XLRE", "XLB"}

        def quotes(*, symbols):
            return [{"symbol": symbol, "price": 100.0, "exchange": "NY",
                     "received_at_ms": int(time.time() * 1000)}
                    for symbol in symbols if symbol in partial]

        with patch.object(industries, "fetch_us_etf_quotes", side_effect=quotes), \
             patch.object(api, "_validated_snapshot_change", return_value=(1.0, "2026-11-24")), \
             patch.object(api, "_us_close_get", return_value=None), \
             patch.object(api, "_last_session_close", return_value=None):
            result = api._get_us_industry_etf_quotes()
        with_rate = {row["symbol"] for row in result if row["change_pct"] is not None}
        self.assertEqual(with_rate, partial)
        for symbol in industries.ETF_TICKERS - partial:
            refresh_at, _ = api._US_INDUSTRY_ETF_CACHE[symbol]
            self.assertLessEqual(refresh_at - time.monotonic(), 300)

    def test_live_websocket_tick_wins_over_rest_snapshot(self):
        # A fresh live Kiwoom tick must win over the REST snapshot for that
        # symbol (the fix for SOXX showing the wrong sign vs its holdings).
        api._US_INDUSTRY_ETF_CACHE.clear()
        live = [{"symbol": "SOXX", "price": 140.0, "change_pct": 5.5,
                 "received_at_ms": int(time.time() * 1000), "stale": False}]

        def rest_quotes(*, symbols):
            return [{"symbol": "SOXX", "price": 130.2, "exchange": "ND",
                     "received_at_ms": int(time.time() * 1000)}]

        with patch.object(api, "_etf_snapshot", return_value=live), \
             patch.object(industries, "fetch_us_etf_quotes", side_effect=rest_quotes), \
             patch.object(api, "_validated_snapshot_change", return_value=(-5.62, "2026-11-24")), \
             patch.object(api, "_us_close_get", return_value=None):
            result = api._get_us_industry_etf_quotes()
        by_symbol = {row["symbol"]: row for row in result}
        self.assertEqual(by_symbol["SOXX"]["change_pct"], 5.5)
        self.assertEqual(by_symbol["SOXX"]["source"], "kiwoom:websocket")

    def test_missing_etf_quotes_overlap_without_extra_calls(self):
        symbols = ("DIA", "SPY", "XLK")
        barrier = threading.Barrier(len(symbols))

        def quote(symbol, exchange, *, token):
            barrier.wait(timeout=2)
            return {"current": "100", "change_pct": "1"}

        with patch.object(industries, "ETF_TICKERS", frozenset(symbols)), \
             patch.object(industries, "fetch_us_etf_marketcap", return_value={"items": []}), \
             patch.object(industries, "fetch_us_etf_exchanges", return_value=dict.fromkeys(symbols, "NY")), \
             patch.object(industries, "fetch_us_quote", side_effect=quote) as calls:
            rows = industries.fetch_us_etf_quotes(token="test")
        self.assertEqual([row["symbol"] for row in rows], list(symbols))
        self.assertEqual(calls.call_count, len(symbols))

    def test_bitcoin_related_companies_are_ranked_by_market_cap(self):
        caps = {"COIN": 10, "MSTR": 50, "MARA": 5, "RIOT": 20, "CLSK": 1}

        def response(api, body, *, token):
            self.assertEqual(api, "usa20100")
            symbol = body["stk_cd"]
            return {"stk_cd": symbol, "stex_tp": "ND", "stk_nm": symbol,
                    "mac": str(caps[symbol]), "cur_prc": "20", "flu_rt": "1"}

        with patch.object(industries, "_call", side_effect=response):
            rows = industries.fetch_us_bitcoin_related_stocks(token="test")
        self.assertEqual([row["symbol"] for row in rows], ["MSTR", "RIOT", "COIN"])


    def test_official_industry_universe_uses_all_41_not_group_averages(self):
        names = [{"inds_cd": str(i), "inds_nm": "업종"+str(i)} for i in range(1,42)]
        returns = [{"inds_cd": str(i), "perf_1d": str(i-21)} for i in range(1,42)]
        result = industries.build_us_official_industry_rows(names, returns)
        self.assertTrue(result["ok"])
        self.assertEqual(result["sector_count"], 41)
        self.assertEqual([r["code"] for r in result["items"][:3]], ["41","40","39"])
        self.assertEqual([r["code"] for r in result["items"][-1:-4:-1]], ["1","2","3"])
        self.assertFalse(industries.build_us_official_industry_rows(names, returns[:-1])["ok"])
        self.assertFalse(industries.build_us_official_industry_rows(names, [{**r,"perf_1d":"0"} for r in returns])["ok"])

    def test_official_stock_ranking_requests_both_directions_and_keeps_signed_rates(self):
        raw = {"result_list": [
            {"stk_cd":"UP","stk_nm":"상승","cur_prc":"10","flu_rt":"10","pred_pre_sig":"2"},
            {"stk_cd":"DOWN","stk_nm":"하락","cur_prc":"10","flu_rt":"9","pred_pre_sig":"5"},
            {"stk_cd":"FLAT","stk_nm":"보합","cur_prc":"10","flu_rt":"0","pred_pre_sig":"3"},
            {"stk_cd":"BAD","stk_nm":"누락","cur_prc":"0","flu_rt":"999"}]}
        with patch.object(industries, "_call", return_value=raw) as call:
            hi = industries.fetch_us_official_rank_members("310", descending=True, token="fixture")
            lo = industries.fetch_us_official_rank_members("310", descending=False, token="fixture")
        self.assertEqual([r["symbol"] for r in hi], ["UP","FLAT","DOWN"])
        self.assertEqual([r["symbol"] for r in lo], ["DOWN","FLAT","UP"])
        self.assertEqual(lo[0]["change_pct"], -9)
        self.assertEqual([c.args[1]["sort_tp"] for c in call.call_args_list], ["1","2"])

    def test_official_rank_cache_fetches_only_six_selected_members_and_keeps_last_good(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        names = [{"inds_cd":str(i),"inds_nm":"업종"+str(i)} for i in range(1,42)]
        perf = [{"inds_cd":str(i),"perf_1d":str(i-21)} for i in range(1,42)]
        raw = industries.build_us_official_industry_rows(names, perf)
        members = [{"symbol":"A","name":"가","change_pct":1},
                   {"symbol":"B","name":"나","change_pct":0},
                   {"symbol":"C","name":"다","change_pct":-1}]
        with TemporaryDirectory() as temp, \
             patch.object(api,"_US_OFFICIAL_RANK_PATH",Path(temp)/"last.json"), \
             patch.dict(api._US_OFFICIAL_RANK_CACHE, {"data":None,"expires_at":0,"mode":None}, clear=True), \
             patch.object(api,"_get_us_industry_maps",return_value={"official":raw}) as maps, \
             patch.object(industries,"fetch_us_official_rank_members",return_value=members) as fetch:
            result = api._get_us_official_ranks()
            self.assertTrue(result["ok"])
            self.assertEqual([r["rank"] for r in result["items"]],[1,2,3])
            self.assertEqual([r["rank"] for r in result["weak_items"]],[41,40,39])
            self.assertEqual(fetch.call_count,6)
            self.assertEqual(api._get_us_official_ranks(),result)
            self.assertEqual(fetch.call_count,6)
            api._US_OFFICIAL_RANK_CACHE["expires_at"] = 0
            maps.return_value = {"official":{**raw,"ok":False}}
            stale = api._get_us_official_ranks()
            self.assertTrue(stale["stale"])
            self.assertEqual(stale["items"],result["items"])
            self.assertEqual(fetch.call_count,6)


if __name__ == "__main__":
    unittest.main()
