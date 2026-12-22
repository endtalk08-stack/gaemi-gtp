"""Checks for backend/data/stock_sector_theme.json (per-ticker sector/theme table)."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = json.loads((ROOT / "backend/data/stock_sector_theme.json").read_text(encoding="utf-8"))
TAXONOMY = json.loads((ROOT / "backend/data/sector_theme.json").read_text(encoding="utf-8"))
SECTORS = {row["id"] for row in TAXONOMY["sectors"]}
THEMES = {row["id"] for row in TAXONOMY["themes"]}
LABELS = {row["id"] for row in TAXONOMY["non_industry_labels"]}
ROWS = TABLE["stocks"] + TABLE["etfs"]


class StockSectorThemeTable(unittest.TestCase):
    def test_taxonomy_version_matches(self):
        self.assertEqual(TABLE["taxonomy_version"], TAXONOMY["version"])

    def test_tickers_are_unique(self):
        tickers = [row["ticker"] for row in ROWS]
        self.assertEqual(len(tickers), len(set(tickers)))

    def test_every_stock_has_one_known_sector(self):
        for row in TABLE["stocks"]:
            with self.subTest(row["ticker"]):
                self.assertEqual(row["kind"], "stock")
                self.assertIn(row["primary_sector_id"], SECTORS)
                self.assertTrue(row["name_ko"] and row["main_business"])

    def test_theme_ids_exist_and_do_not_repeat(self):
        for row in ROWS:
            with self.subTest(row["ticker"]):
                self.assertTrue(set(row["theme_ids"]) <= THEMES, set(row["theme_ids"]) - THEMES)
                self.assertEqual(len(row["theme_ids"]), len(set(row["theme_ids"])))

    def test_same_company_rows_match(self):
        by_ticker = {row["ticker"]: row for row in TABLE["stocks"]}
        for row in TABLE["stocks"]:
            main = row.get("same_company_as")
            if main:
                with self.subTest(row["ticker"]):
                    self.assertIn(main, by_ticker)
                    self.assertEqual(row["primary_sector_id"], by_ticker[main]["primary_sector_id"])
                    self.assertEqual(row["theme_ids"], by_ticker[main]["theme_ids"])

    def test_korean_and_us_share_same_sector_and_theme_ids(self):
        by_ticker = {row['ticker']: row for row in TABLE['stocks']}
        kr = [row for row in TABLE['stocks'] if row.get('market') == 'KR']
        self.assertGreaterEqual(len(kr), 13)
        self.assertEqual(by_ticker['000660']['primary_sector_id'], by_ticker['MU']['primary_sector_id'])
        self.assertIn('hbm', by_ticker['000660']['theme_ids'])
        self.assertIn('hbm', by_ticker['MU']['theme_ids'])
        self.assertEqual(by_ticker['451760']['primary_sector_id'], by_ticker['RKLB']['primary_sector_id'])

    def test_etf_rows(self):
        stocks = {row["ticker"] for row in TABLE["stocks"]}
        for row in TABLE["etfs"]:
            with self.subTest(row["ticker"]):
                self.assertEqual(row["kind"], "etf")
                self.assertIsInstance(row["leverage"], int)
                self.assertNotEqual(row["leverage"], 0)
                self.assertTrue(row["tracks"])
                self.assertTrue(row["primary_sector_id"] is None or row["primary_sector_id"] in SECTORS)
                self.assertTrue(set(row["non_industry_labels"]) <= LABELS)
                # An ETF has a sector, or a GICS sector, or a non-industry label; never nothing.
                self.assertTrue(row["primary_sector_id"] or row.get("gics_sector") or row["non_industry_labels"])
                if row.get("underlying_ticker"):
                    self.assertIn(row["underlying_ticker"], stocks)


class GeneratedSiteCopy(unittest.TestCase):
    def test_functions_copy_matches_the_table(self):
        spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build_stock_taxonomy_js.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        current = (ROOT / "functions/_lib/stock-taxonomy.js").read_text(encoding="utf-8")
        self.assertEqual(current, build.render(),
                         "run: python3 scripts/build_stock_taxonomy_js.py")


if __name__ == "__main__":
    unittest.main()
