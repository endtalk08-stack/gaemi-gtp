"""Browser geometry regression for compact popular rows, using synthetic quotes only."""
from pathlib import Path
from html.parser import HTMLParser
import shutil, subprocess, tempfile, json

ROOT=Path(__file__).resolve().parents[1]
HTML="<!doctype html><html class=\"dark\" data-broadcast-market-layout><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\"><link rel=\"stylesheet\" href=\"__THEME__\"><link rel=\"stylesheet\" href=\"__SIDEBAR__\"><link rel=\"stylesheet\" href=\"__TRADING__\"><link rel=\"stylesheet\" href=\"__POPULAR__\"><style>body{margin:0;background:#101114;font-family:Arial,\"Noto Sans CJK KR\",sans-serif;color:#dcdde1}#leftMarketSidebar{width:478px;position:relative;display:block}#leftMarketSidebar [data-portable-widget-slot]{display:flex;flex-direction:column;padding:8px 16px;min-width:0}#metrics{position:absolute;top:700px;left:0;white-space:pre-wrap;color:white;font-size:12px}</style></head><body><aside id=\"leftMarketSidebar\"><div data-portable-widget-slot=\"left\"><div data-kr-popular-target></div></div></aside><pre id=\"metrics\"></pre><script>\nwindow.GaemiGTPPageMode='broadcast';localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','__MARKET__');window.setInterval=()=>0;\nwindow.GaemiGTPRisingSectorWidget={currentDirection:()=> 'up'};\nwindow.GaemiGTPBroadcastSideRoll={subscribe:()=>()=>{},animate(){}};\nconst isKr='__MARKET__'==='kr',now=Date.now(),first={rank:1,name:isKr?'빅웨이브로보틱스':'스페이스X',symbol:isKr?'0035S0':'SPCX',change_pct:-0.19,sector_labels:[isKr?'기계장비':'통신']},second={rank:2,name:isKr?'삼성전자':'애플',symbol:isKr?'005930':'AAPL',change_pct:-1.04,sector_labels:['정보기술']};\nconst items=[first,second,...Array.from({length:18},(_,i)=>({rank:i+3,name:'테스트종목'+i,symbol:isKr?String(100000+i):'TEST'+i,change_pct:1.2,sector_labels:['반도체']}))];\nwindow.fetch=async()=>({ok:true,json:async()=>({ok:true,market:'__MARKET__',rank_as_of:new Date(now).toISOString(),items})});\nconst title=isKr?'빅웨이브로보틱스, 신규 로봇 자동화 설비 공급 계약 체결':'스페이스X, 2027년 6월 대규모 주식 락업 해제 예정';\nwindow.GaemiGTPNewsData={subscribe:()=>()=>{},attachPopularStockNews:d=>d?({...d,items:d.items.map((r,i)=>({...r,related_article:i===0?{title,published_at:new Date(now-36000000).toISOString()}:null}))}):d};\nwindow.GaemiGTPUsMacroNews={load:async()=>[],rows:()=>[]};\n</script><script src=\"__POPULARJS__\"></script><script>\ndocument.addEventListener('DOMContentLoaded',()=>{const host=document.querySelector('[data-kr-popular-target]');host.querySelector('[data-kr-popular-toggle]').click();\n const capture=()=>{const rows=host.querySelectorAll('#krPopularRows > li');if(!rows.length){setTimeout(capture,20);return}\n const textMeasure=(el)=>({text:el.textContent,client:el.clientWidth,scroll:el.scrollWidth,font:getComputedStyle(el).fontSize,color:getComputedStyle(el).color,line:getComputedStyle(el).lineHeight});\n const first=rows[0],second=rows[1];const a=first.querySelector('.kr-popular__related-news .kr-popular__issue');\n const metrics={market:'__MARKET__',count:rows.length,name:textMeasure(first.querySelector('.market-stock-name')),shortName:textMeasure(second.querySelector('.market-stock-name')),article:textMeasure(a),rate:textMeasure(first.querySelector('.kr-popular__rate')),positiveRate:textMeasure(rows[2].querySelector('.kr-popular__rate')),time:textMeasure(first.querySelector('.kr-popular__article-age')),rowHeight:Math.round(first.getBoundingClientRect().height),titleLine:Math.round(a.getBoundingClientRect().height)};\n document.querySelector('#metrics').textContent=JSON.stringify(metrics);\n };\n setTimeout(capture,50);\n});</script></body></html>"
class Metrics(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.inside=False;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=="pre" and dict(attrs).get("id")=="metrics":self.inside=True
    def handle_endtag(self,tag):
        if tag=="pre":self.inside=False
    def handle_data(self,data):
        if self.inside:self.parts.append(data)
def main():
    chrome=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        print("Popularity text browser test unavailable: no Chrome binary");return
    for market in ("us","kr"):
        html=HTML.replace("__MARKET__",market)
        for key,path in {"THEME":"frontend/theme/theme.css","SIDEBAR":"frontend/shell/left-market-sidebar/market-sidebar.css","TRADING":"frontend/widgets/trading-value/trading-value.css","POPULAR":"frontend/widgets/kr-popular/kr-popular.css","POPULARJS":"frontend/widgets/kr-popular/kr-popular.js"}.items():
            html=html.replace("__"+key+"__",(ROOT/path).as_uri())
        with tempfile.TemporaryDirectory() as tmp:
            fixture=Path(tmp)/"fixture.html";fixture.write_text(html,encoding="utf-8")
            proc=subprocess.run([chrome,"--headless","--no-sandbox","--disable-gpu","--disable-dev-shm-usage","--disable-background-networking","--allow-file-access-from-files","--window-size=1920,1080","--virtual-time-budget=3000","--user-data-dir="+tmp+"/profile","--dump-dom",fixture.as_uri()],capture_output=True,text=True,timeout=60,check=True)
        parser=Metrics();parser.feed(proc.stdout);data=json.loads("".join(parser.parts));print("Popularity browser fit:",json.dumps(data,ensure_ascii=False))
        assert data["count"]==10,data
        assert data["rate"]["color"]=="rgb(239, 83, 80)" and data["positiveRate"]["color"]=="rgb(38, 166, 154)",data
        for k in ("name","article"):
            m=data[k];assert m["client"]>0 and m["scroll"]<=m["client"]+1,m
        assert data["article"]["text"].endswith("예정" if market=="us" else "체결"),data
        assert data["shortName"]["font"]=="21px" and data["rate"]["font"]=="21px",data
        assert data["article"]["line"]=="24px" and data["titleLine"]==24,data
if __name__=="__main__":main()
