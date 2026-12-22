import unittest
from datetime import datetime, timedelta
from backend.us_popular_surge import KST, make_articles, session_day, process, PUBLIC_KEY, RANK_KEY, PROFILE_KEY, EXTRA_KEY

class SurgeTests(unittest.TestCase):
 def setUp(self):
    self.now=datetime(2026,12,23,5,42,tzinfo=KST)
    self.known={"SOXL":{"name":"SOXL","intro":"SOXL은 반도체 지수의 하루 수익률 3배를 목표로 하는 ETF다. 추종 지수의 주요 구성 종목은 인텔, AMD 등이다.","kind":"etf"},"IONQ":{"name":"아이온큐","intro":"아이온큐는 양자컴퓨터를 개발하는 기업이다.","kind":"stock"}}
 def snapshot(self,now,change=-14.78,second=15.2):
    return {"ok":True,"market":"us","window":"1m","rank_as_of":now.isoformat(),"items":[{"rank":i,"symbol":"SOXL" if i==1 else "IONQ" if i==2 else "Z"+str(i),"name":"미국 반도체 레버리지 ETF" if i==1 else "아이온큐" if i==2 else "기타","change_pct":change if i==1 else second if i==2 else 0} for i in range(1,21)]}
 def test_examples_and_direction(self):
    a,p=make_articles(self.snapshot(self.now),self.now,[],self.known)
    self.assertEqual([r["lines"][0] for r in a],["SOXL이 14% 이상 급락했다.","아이온큐가 15% 이상 급등했다."])
    self.assertTrue(all(len(r["lines"])==2 and "순위" not in " ".join(r["lines"]) for r in a))
    self.assertEqual(a[0]["session_date"],"2026-12-22")
    self.assertEqual(p,[])
    self.assertEqual(make_articles(self.snapshot(self.now,20,-20),self.now,a,self.known)[0],[])
 def test_cross_midnight_and_invalid(self):
    prior=self.now.replace(day=22,hour=23)
    old,_=make_articles(self.snapshot(prior),prior,[],self.known)
    self.assertEqual(make_articles(self.snapshot(self.now),self.now,old,self.known)[0],[])
    self.assertEqual(make_articles(self.snapshot(self.now-timedelta(minutes=4)),self.now,[],self.known)[0],[])
    self.assertEqual(make_articles(self.snapshot(self.now,9.99,-9.99),self.now,[],self.known)[0],[])
    a,p=make_articles(self.snapshot(self.now),self.now,[],{})
    self.assertEqual(a,[]);self.assertEqual(p,["SOXL","IONQ"])
    tomorrow=self.now+timedelta(days=1)
    self.assertEqual(len(make_articles(self.snapshot(tomorrow),tomorrow,old,self.known)[0]),2)
if __name__=="__main__":unittest.main()
