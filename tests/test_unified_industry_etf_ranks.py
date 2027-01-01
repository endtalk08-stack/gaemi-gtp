import datetime as dt
import unittest
from backend.providers import unified_industry_etf_ranks as r

class TestIndustryRanks(unittest.TestCase):
 def setUp(self):self.reg=r.load_registry();self.now=dt.datetime(2027,1,2,0,tzinfo=dt.timezone.utc)
 def test_registry_counts_and_top_three(self):
  self.assertEqual([len(self.reg['markets'][m]) for m in ('kr','us')],[33,36]);self.assertTrue(all(len(x['members'])==3 for m in ('kr','us') for x in self.reg['markets'][m]));self.assertTrue(all(x['members']==sorted(x['members'],key=lambda h:(-h['market_cap'],h['symbol'])) for m in ('kr','us') for x in self.reg['markets'][m]))
 def test_closed_day_seed_is_exact(self):
  for market,day,first in [('us','2026-12-31','COPX'),('kr','2026-12-30','228810')]:
   rows=self.reg['markets'][market];rates={x['code']:x['close_seed']['change_pct'] for x in rows}
   self.assertEqual(r.phase(market,self.now),('close',day));self.assertTrue(all(x['close_seed']['session_date']==day for x in rows));a,b=r.selected_rank(rows,rates,{});self.assertEqual(a[0]['code'],first);self.assertEqual([x['rank'] for x in a+b],[1,2,3,len(rows),len(rows)-1,len(rows)-2]);self.assertTrue(all(not x['stocks'] for x in a+b))
   with self.assertRaises(ValueError):r.selected_rank(rows,{k:v for k,v in rates.items() if k!=first},{})
 def test_quote_validation_and_batching(self):
  symbols=[str(x).zfill(6) for x in range(33)];seen=[]
  def request(path,tr,params,creds):
   group=[v for k,v in params.items() if k.startswith('FID_INPUT_ISCD')];seen.append(len(group));return {'output':[{'inter_shrn_iscd':x,'inter2_prpr':'105','inter2_prdy_clpr':'100','prdy_ctrt':'5','prdy_vrss_sign':'2'} for x in group]}
  self.assertEqual(len(r.kr_bulk(symbols,None,request)),33);self.assertEqual(seen,[20,13])
  row={'code':'COPX','exchange':'AMS'}
  def price(*a):return {'output':{'rsym':'DAMSCOPX','last':'105','base':'100','rate':'5'}}
  self.assertAlmostEqual(r.us_live(row,100,None,price),5)
  with self.assertRaises(ValueError):r.us_live(row,90,None,price)
 def test_member_rates_preserve_cap_order(self):
  rows=self.reg['markets']['us'];rates={x['code']:x['close_seed']['change_pct'] for x in rows}; first=next(x for x in rows if x['code']=='COPX');members={h['symbol']:-10+i*9 for i,h in enumerate(first['members'])};strong,_=r.selected_rank(rows,rates,members);self.assertEqual([x['symbol'] for x in strong[0]['stocks']],[h['symbol'] for h in first['members']]);self.assertEqual([x['change_pct'] for x in strong[0]['stocks']],list(members.values()))
if __name__=='__main__':unittest.main()
