"""Read-only market cap vs current Edaily RSS. No AI calls or production writes."""
import datetime as dt, email.utils, html, json, re, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET

def fetch(u):
    q=urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0","Accept":"*/*"})
    with urllib.request.urlopen(q,timeout=9) as r:
        raw=r.read(3000000)
        return raw.decode(r.headers.get_content_charset() or 'utf-8','replace')

def market(pair):
    n,section=pair
    for u in [f"https://m.stock.naver.com/api/stocks/marketValue/{section}?page=1&pageSize=50", f"https://m.stock.naver.com/api/stocks/marketValue/{section}?pageSize=50"]:
        try:
            data=json.loads(fetch(u))
            rows=data.get("stocks",[]) if isinstance(data,dict) else data
            out=[]
            for r in rows:
                name=r.get("stockName") or r.get("name"); code=r.get("itemCode") or r.get("stockCode"); val=r.get("marketValue") or r.get("marketCap")
                if not (name and code and val): continue
                if re.fullmatch(r"[\d,]+",str(val)): out.append((int(str(val).replace(",","")),name,code,section))
            if len(out)>=30:return u,out
        except Exception: pass
    def desktop(page):
        u=f"https://finance.naver.com/sise/sise_market_sum.naver?sosok={n}&page={page}"
        raw=fetch(u)
        out=[]
        for row in re.findall(r'<tr\b.*?</tr>',raw,re.S|re.I):
            a=re.search(r'code=([0-9A-Za-z]{6})[^>]*class=["\']tltle["\'][^>]*>([^<]+)',row)
            cells=re.findall(r'<td[^>]+class=["\']number["\'][^>]*>(.*?)</td>',row,re.S)
            if not a or len(cells)<6:continue
            v=re.sub(r'<[^>]*>|,|\s','',cells[4])
            if v.isdigit():out.append((int(v),html.unescape(a[2]).strip(),a[1],section))
        return u,out
    u,out=desktop(1)
    if len(out)<32: _,extra=desktop(2);out+=extra
    if len(out)<30:raise RuntimeError("market cap rows missing")
    return u,out

def clean(s):return unicodedata.normalize('NFKC',html.unescape(re.sub(r'<[^>]*>',' ',s or '')))
def match(t,n,c):
    aliases={'SK하이닉스':['SK하닉','하이닉스'],'삼성전자':['삼전'],'NAVER':['네이버'],'HD현대중공업':['현대중공업'],'한화에어로스페이스':['한화에어로'],'POSCO홀딩스':['포스코홀딩스'],'LG에너지솔루션':['LG엔솔'],'삼성바이오로직스':['삼성바이오','삼바'],'두산에너빌리티':['두산에너빌'],'한국전력':['한전'],'현대차':['현대자동차'],'HD한국조선해양':['한국조선해양'],'메리츠금융지주':['메리츠금융'],'KT&G':['KT＆G']}
    for k in [n,*aliases.get(n,[])]:
        suffix=r"(?![A-Za-z0-9]|우(?:B|선주)?(?=[\s,.·)]|$))"
        if re.search(r'(?<![A-Za-z0-9가-힣])'+re.escape(k)+suffix,t,re.I):return True
    return bool(re.search(r'[\(（]'+re.escape(c)+r'[\)）]',t,re.I))
def main():
    with ThreadPoolExecutor(max_workers=3) as ex:
        rss_url="http://rss.edaily.co.kr/stock_news.xml"
        rss=ex.submit(fetch,rss_url)
        ks=ex.submit(market,(0,"KOSPI"))
        kq=ex.submit(market,(1,"KOSDAQ"))
        ksu,a=ks.result(); kqu,b=kq.result()
        root=ET.fromstring(rss.result())
    if not (max(x[0] for x in a)>max(x[0] for x in b) and max(x[0] for x in a)>1000000 and max(x[0] for x in b)>50000):
        raise RuntimeError("unexpected market cap scale")
    etf=re.compile(r'^(?:KODEX|TIGER|RISE|ACE |SOL |KoAct|PLUS |HANARO|TIMEFOLIO|KIWOOM |WON |1Q |파워 |마이티 |히어로즈 )|\bETN\b|스팩')
    eq=[r for r in a+b if not etf.search(r[1])]
    common=[r for r in eq if not re.search(r'우(?:B|C)?$|[0-9]+우(?:B|C)?$',r[1]) or r[1] in ('진에어','대한항공')]
    top_all=sorted(eq,reverse=True)[:30]; top=sorted(common,reverse=True)[:30]
    day=dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    records=[]
    for e in root.findall(".//item"):
        title=clean(e.findtext("title")); summary=clean(e.findtext("description")); link=(e.findtext("link") or '').strip()
        try:d=email.utils.parsedate_to_datetime(e.findtext("pubDate")).astimezone(day.tzinfo)
        except Exception:continue
        if not any(x['url']==link for x in records):records.append({"title":title,"url":link,"pub":d.isoformat(),"summary":summary})
    def stats(group):
        matched=[]
        for r in records:
            if r['pub'][:10]!=day.date().isoformat():continue
            head=[n for _,n,c,_ in group if match(r['title'],n,c)]
            mention=[n for _,n,c,_ in group if n not in head and match(r['summary'],n,c)]
            if head or mention:matched.append({"time":r['pub'][11:16],"title":r["title"],"url":r["url"],"title_match":head,"description_only":mention})
        return {"names":[[n,c,section,v] for v,n,c,section in group],"matched":matched}
    print("EDAILY_MC30="+json.dumps({"checked":day.isoformat(),"rss":rss_url,"count":len(records),"today":sum(r['pub'][:10]==day.date().isoformat() for r in records),"oldest":min((r['pub'] for r in records),default=None),"newest":max((r['pub'] for r in records),default=None),"naver":[ksu,kqu],"common":stats(top),"with_preferred":stats(top_all)},ensure_ascii=False),flush=True)
main()
