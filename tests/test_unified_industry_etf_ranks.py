import datetime as dt
import unittest
from backend.providers import unified_industry_etf_ranks as r

class TestIndustryRanks(unittest.TestCase):
 def setUp(self):self.reg=r.load_registry();self.now=dt.datetime(2027,1,2,0,tzinfo=dt.timezone.utc)
 def test_registry_counts_and_actual_members(self):
  self.assertEqual([len(self.reg['markets'][m]) for m in ('kr','us')],[33,36])
  self.assertGreater(sum(len(x['members']) for x in self.reg['markets']['us']),1500)
  self.assertGreater(sum(len(x['members']) for x in self.reg['markets']['kr']),500)
  for market in ('kr','us'):
   for row in self.reg['markets'][market]:
    self.assertEqual(row['eligible_members'],len(row['members']))
    self.assertEqual(len(row['members']),len({h['symbol'] for h in row['members']}))
  self.assertEqual(len(next(x for x in self.reg['markets']['kr'] if x['code']=='462010')['members']),19)
  for code,expected in [('244580',50),('385510',85),('117460',32)]:
   row=next(x for x in self.reg['markets']['kr'] if x['code']==code)
   self.assertEqual(len(row['members']),expected);self.assertEqual(row['fund_holdings_coverage'],'reported_complete')
  for code in ('XBI','IGV','KBE','KRE'):
   row=next(x for x in self.reg['markets']['us'] if x['code']==code)
   self.assertGreater(len(row['members']),100);self.assertEqual(row['fund_holdings_coverage'],'issuer_complete')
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
 def test_member_rates_rank_movers_not_cap(self):
  rows=self.reg['markets']['kr'];rates={x['code']:x['close_seed']['change_pct'] for x in rows}
  first=next(x for x in rows if x['code']=='228810')
  last=next(x for x in rows if x['code']=='117700')
  members={h['symbol']:i-2 for i,h in enumerate(first['members'])}
  members.update({h['symbol']:2-i for i,h in enumerate(last['members'])})
  strong,weak=r.selected_rank(rows,rates,members)
  self.assertEqual([x['symbol'] for x in strong[0]['stocks']],[x['symbol'] for x in first['members'][-3:][::-1]])
  self.assertEqual([x['symbol'] for x in weak[0]['stocks']],[x['symbol'] for x in last['members'][-3:][::-1]])
  self.assertEqual(strong[0]['member_valid_count'],len(first['members']))
  self.assertEqual(weak[0]['member_valid_count'],len(last['members']))
  self.assertEqual(strong[0]['change_pct'],rates['228810'])
  self.assertTrue(all(x['change_pct']>0 for x in strong[0]['stocks']))
  self.assertTrue(all(x['change_pct']<0 for x in weak[0]['stocks']))
 def test_missing_and_wrong_direction_excluded(self):
  rows=self.reg['markets']['kr'];rates={x['code']:x['close_seed']['change_pct'] for x in rows};first=next(x for x in rows if x['code']=='228810')
  members={first['members'][0]['symbol']:2,first['members'][1]['symbol']:-1}
  strong,_=r.selected_rank(rows,rates,members)
  self.assertEqual(len(strong[0]['stocks']),1);self.assertEqual(strong[0]['member_valid_count'],2)
if __name__=='__main__':unittest.main()
