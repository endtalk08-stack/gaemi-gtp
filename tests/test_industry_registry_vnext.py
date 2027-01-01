import json
import unittest
from pathlib import Path

from backend.providers.industry_registry_vnext import make_tree, registered_memberships, sector_rank, related_news

class IndustryRegistryPreview(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(Path("docs/industry-registry-migration-review-20270101.json").read_text())
        self.tree=make_tree(self.data["groups"],self.data["nodes"])
    def test_all_existing_industries_present(self):
        self.assertEqual(len(self.data["nodes"]),360)
        self.assertEqual(len(self.data["official_industry_codes"]["codes"]),41)
        self.assertEqual(self.tree["copper"]["parent_id"],"metals")
        self.assertEqual(len(self.data["copper_pilot"]["etfs"]),9)
        self.assertTrue(all(x["quote_verified"] for x in self.data["copper_pilot"]["etfs"]))
    def test_shared_company_links_no_ai(self):
        registered=[{"market":"kr","ticker":"025820","primary_sector_id":"metals","theme_ids":["copper","copper"]},
                    {"market":"us","ticker":"TGB","primary_sector_id":"metals","theme_ids":["copper"]},
                    {"market":"us","ticker":"UNKNOWN","primary_sector_id":"not_registered","theme_ids":[]}]
        member,unknown=registered_memberships(self.tree,registered)
        self.assertEqual(len(member["copper"]),2)
        self.assertEqual(len(unknown),1)
        rows=[{"id":"1","registered_stock_targets":[{"market":"kr","ticker":"025820"}],"related_themes":["ai"]},
              {"id":"2","industry_id":"copper"},{"id":"3","related_themes":["copper"]}]
        self.assertEqual([r["id"] for r in related_news("copper",rows,member)],["1","2"])
    def test_real_quote_shadow_rank_no_partial(self):
        # Only a two-proxy shadow test, not a claim about the whole market.
        entries=[{"market":"us","industry_id":"copper","ticker":"COPX","asset_type":"equity","rank_approved":True},
                 {"market":"us","industry_id":"oil_gas","ticker":"XLE","asset_type":"equity","rank_approved":True}]
        q={("us","COPX"):{"session_date":"2026-12-31","change_pct":7.2866894197952226},
           ("us","XLE"):{"session_date":"2026-12-31","change_pct":0.1116961863730559}}
        rank=sector_rank(entries,q,"us","2026-12-31")
        self.assertTrue(rank["ok"])
        self.assertEqual(rank["items"][0]["industry_id"],"copper")
        self.assertEqual(rank["scope_count"],2)
        self.assertFalse(sector_rank(entries,{("us","XLE"):q[("us","XLE")]},"us","2026-12-31")["ok"])
        self.assertFalse(sector_rank(entries,q,"us","2027-01-01")["ok"])
        bad=[dict(entries[0],leverage=2)]
        with self.assertRaises(ValueError):sector_rank(bad,q,"us","2026-12-31")

if __name__=="__main__":unittest.main()
