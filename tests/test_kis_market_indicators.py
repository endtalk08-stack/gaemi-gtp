import datetime as dt
import io
import json
import unittest
from unittest.mock import patch
from backend import kis_market_indicators as job

NOW = dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc)

def payload(symbol='SOX'):
    return {'rt_cd':'0','output1':{'stck_shrn_iscd':symbol,'ovrs_nmix_prpr':'9362.48','prdy_ctrt':'-6.40'},
            'output2':[{'stck_bsop_date':'20261204','ovrs_nmix_prpr':'9362.48'},
                       {'stck_bsop_date':'20261203','ovrs_nmix_prpr':'10002.29'}]}

class IndicatorsTest(unittest.TestCase):
    def tearDown(self): job._cache.clear()
    def test_normalization_preserves_trading_date_and_series(self):
        row=job.normalize(payload(),'sox',NOW)
        self.assertEqual(row['as_of'],'2026-12-04')
        self.assertEqual(row['rows'][0]['date'],'2026-12-03')
        self.assertEqual(row['price'],9362.48)
        for data in [dict(payload(),rt_cd='1'),payload('OTHER'),dict(payload(),output2=[])]:
            with self.assertRaises(ValueError):job.normalize(data,'sox',NOW)
    def test_cache_failure_keeps_last_value_without_changing_its_date(self):
        good=job.normalize(payload(),'sox',NOW)
        job._cache['sox']=(-1000,good)
        with patch.dict(job.os.environ,{'KIS_APP_KEY':'test','KIS_APP_SECRET':'test'}), patch.object(job,'get_access_token',return_value='test'):
            def fail(*a,**k):raise OSError('offline')
            row=job.snapshot('sox',fail)
        self.assertTrue(row['stale']);self.assertEqual(row['as_of'],'2026-12-04')
        self.assertEqual(row['price'],9362.48)
        self.assertFalse(job.snapshot('unsupported')['ok'])
    def test_known_symbols_are_get_only_and_cached(self):
        calls=[]
        def fetch(req,**kwargs):
            calls.append(req)
            data=payload()
            today=dt.datetime.now(dt.timezone.utc).date()
            data['output2'][0]['stck_bsop_date']=today.strftime('%Y%m%d')
            data['output2'][1]['stck_bsop_date']=(today-dt.timedelta(days=1)).strftime('%Y%m%d')
            return io.BytesIO(json.dumps(data).encode())
        with patch.dict(job.os.environ,{'KIS_APP_KEY':'test','KIS_APP_SECRET':'test'}), patch.object(job,'get_access_token',return_value='test'):
            first=job.snapshot('sox',fetch)
            second=job.snapshot('sox',fetch)
        self.assertTrue(first['ok']);self.assertEqual(first,second)
        self.assertEqual(len(calls),1);self.assertEqual(calls[0].get_method(),'GET')
        self.assertIn('FID_INPUT_ISCD=SOX',calls[0].full_url)
