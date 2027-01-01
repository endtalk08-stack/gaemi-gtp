import json,unittest
from backend.providers.etf22_registry_rules import *
ACTUAL=json.loads("[{\"ticker\":\"XLK\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.367624810892587,\"turnover_usd\":1311423044,\"verified\":true},{\"ticker\":\"XLV\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.5755395683453179,\"turnover_usd\":1339576071,\"verified\":true},{\"ticker\":\"XLF\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.9561609236875324,\"turnover_usd\":1431152927,\"verified\":true},{\"ticker\":\"XLY\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.7222977566281541,\"turnover_usd\":572302884,\"verified\":true},{\"ticker\":\"XLC\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.5065502183406068,\"turnover_usd\":538101490,\"verified\":true},{\"ticker\":\"XLI\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.4890702245517917,\"turnover_usd\":1082585888,\"verified\":true},{\"ticker\":\"XLP\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.24971623155505274,\"turnover_usd\":590119470,\"verified\":true},{\"ticker\":\"XLE\",\"session_date\":\"2026-12-31\",\"change_pct\":0.1116961863730559,\"turnover_usd\":1395126047,\"verified\":true},{\"ticker\":\"XLU\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.8837209302325677,\"turnover_usd\":561961973,\"verified\":true},{\"ticker\":\"XLRE\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.3321291487920495,\"turnover_usd\":234192313,\"verified\":true},{\"ticker\":\"XLB\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.42743741095053744,\"turnover_usd\":505201087,\"verified\":true},{\"ticker\":\"SOXX\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.5600058046727705,\"turnover_usd\":2645350143,\"verified\":true},{\"ticker\":\"XBI\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.4062110987355094,\"turnover_usd\":860879317,\"verified\":true},{\"ticker\":\"IGV\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.8239416611421579,\"turnover_usd\":485401704,\"verified\":true},{\"ticker\":\"CIBR\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.2308930008045116,\"turnover_usd\":446437617,\"verified\":true},{\"ticker\":\"IYZ\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.126633618747186,\"turnover_usd\":27873616,\"verified\":true},{\"ticker\":\"FDN\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.662627121646997,\"turnover_usd\":41695012,\"verified\":true},{\"ticker\":\"UFO\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.3962357602773747,\"turnover_usd\":11944424,\"verified\":true},{\"ticker\":\"XRT\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.7681228996639256,\"turnover_usd\":450528937,\"verified\":true},{\"ticker\":\"DRIV\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.15165526169780286,\"turnover_usd\":1008288,\"verified\":true},{\"ticker\":\"AWAY\",\"session_date\":\"2026-12-31\",\"change_pct\":-0.5334170065892763,\"turnover_usd\":78629,\"verified\":true},{\"ticker\":\"VOLT\",\"session_date\":\"2026-12-31\",\"change_pct\":-1.3809666766736783,\"turnover_usd\":7767629,\"verified\":true}]")
class TestETF22Rules(unittest.TestCase):
    def test_actual_quote_direction(self):
        result=rank_sectors(ACTUAL,"2026-12-31")
        self.assertEqual([x["ticker"] for x in result["strong"]],["XLE"])
        self.assertEqual([x["ticker"] for x in result["weak"]],["SOXX","XLI","VOLT"])
        self.assertEqual(len(result["all"]),22)
    def test_missing_quote_and_date_fail(self):
        with self.assertRaises(ValueError):rank_sectors(ACTUAL[:-1],"2026-12-31")
        with self.assertRaises(ValueError):rank_sectors(ACTUAL,"2027-01-01")
    def test_alphabet_occurs_in_multiple_funds_but_is_not_cybersecurity_primary(self):
        r=company_labels(("XLC","CIBR","FDN","DRIV"))
        self.assertEqual(r["primary_sector_etf"],"XLC")
        self.assertIn("CIBR",r["related_etfs"])
        self.assertEqual(company_labels(("IGV",))["primary_status"],"unclassified")
    def test_partial_holdings_no_publication(self):
        rows=[{"etf":e,"holdings_as_of":"2026-12-30","complete":True,"source":"https://example.com/fund","source_verified":True,"member_count":1,"members":[{"symbol":"X","exchange":"NAS","asset_type":"equity","listing_verified":True}]} for e in SECTOR_ETFS]
        with self.assertRaisesRegex(ValueError,"data_usage_not_approved"):validate_registry(rows,"2026-12-31")
        rows[SECTOR_ETFS.index("UFO")]["complete"]=False
        with self.assertRaisesRegex(ValueError,"unverified_holdings:UFO"):validate_registry(rows,"2026-12-31",commercial_approved=True)
    def test_unreviewed_high_return_blocks_global_top_claim(self):
        quotes=[{"ticker":s,"session_date":"2026-12-31","change_pct":x,"verified":True} for s,x in [("UCOP",20.07),("CPMN",15.44),("COPJ",8.91),("COPX",7.29)]]
        reg={"UCOP":{"verified":True,"source":"https://example.com","product_type":"commodity_unlevered","leveraged":True},"COPJ":{"verified":True,"source":"https://example.com","product_type":"industry_equity","theme_id":"copper"},"COPX":{"verified":True,"source":"https://example.com","product_type":"industry_equity","theme_id":"copper"}}
        r=rank_theme_candidates(quotes,reg,"2026-12-31",set(q["ticker"] for q in quotes))
        self.assertEqual(len(r["up"]),1)
        self.assertEqual(r["up"][0]["ticker"],"COPJ")
        self.assertFalse(r["up"][0]["claim_full_rank"])
        self.assertIn("CPMN",r["unreviewed_above_or_within_up"])
if __name__=="__main__":unittest.main()
