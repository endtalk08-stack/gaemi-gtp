"""Read-only Chrome layout fixture: real broadcast CSS and dock code, no market requests."""
from pathlib import Path
from html.parser import HTMLParser
import shutil
import subprocess
import tempfile
import json

ROOT = Path(__file__).resolve().parents[1]
HTML = "<!doctype html><html class=\"dark\" data-broadcast-market-layout><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\"><link rel=\"stylesheet\" href=\"__THEME__\"><link rel=\"stylesheet\" href=\"__DOCKCSS__\"><style>body{margin:0;background:#101114;color:#dcdde1;font-family:Arial,\"Noto Sans CJK KR\",sans-serif}#mainContent{width:916px}#centralWidgetDock{width:916px;background:#101114}#centralWidgetDockBody{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:8px!important;width:100%;padding:0}#rightPanelContent{width:466px;background:#101114}#leftMarketSidebar{width:478px;background:#101114}body{display:flex;gap:12px;align-items:flex-start}#metrics{position:absolute;top:600px;left:0}.central-widget-card--kospi {width:100%;padding-right:28px;background:transparent!important}#metrics{font-size:11px;white-space:pre-wrap;color:white} @media(max-width:450px){#centralWidgetDock{width:100%}}</style></head><body><main id=\"mainContent\"><section class=\"central-widget-dock\" id=\"centralWidgetDock\"><div class=\"central-widget-dock__body\" id=\"centralWidgetDockBody\"></div></section></main><aside id=\"rightPanel\"><div id=\"rightPanelContent\"></div></aside><aside id=\"leftMarketSidebar\"><div class=\"flex-1 overflow-y-auto\"></div></aside><pre id=\"metrics\"></pre><script>window.GaemiGTPPageMode='broadcast';window.fetch=async()=>({ok:false});window.setInterval=()=>0;localStorage.setItem('gaemiGTP_central_widget_dock_broadcast_v2',JSON.stringify(['us-10y','qqq','usdkrw','kospi-index','gold']));localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');localStorage.setItem('gaemiGTP_widget_placements_v1',JSON.stringify({'us-10y':'center','qqq':'center','usdkrw':'right','kospi-index':'right','gold':'center'}));</script><script src=\"__CATALOG__\"></script><script src=\"__DOCKJS__\"></script><script>window.addEventListener('DOMContentLoaded',()=>{const d=document;const fixture={'us-10y':['5.06%','-0.01%p'],'us-2y':['4.17%','+0.02%p'],'qqq':['661.93','-1.15%'],'spy':['689.45','-1.22%'],'dia':['484.58','+0.55%'],'dollar-index':['98.65','+0.25%'],'usdkrw':['1,329.13','-0.43%'],'kospi-index':['5,246.43','+0.44%'],'kosdaq-index':['1,098.13','+0.67%'],'night-futures':['721.35','-0.68%'],gold:['3,565.11','-0.56%'],copper:['6.009','-0.43%']};for(const [id,[price,pct]] of Object.entries(fixture)){const c=d.querySelector('[data-central-widget-id=\"'+id+'\"]');const v=c.querySelector(':scope > .central-widget-card__kospi-body strong'), p=c.querySelector(':scope > .central-widget-card__kospi-body .central-widget-card__kospi-change');v.textContent=price;p.textContent=pct;p.classList.add('central-widget-card__kospi-change--'+(pct[0]==='+'?'up':'down'));}const q=d.querySelector('[data-central-widget-id=qqq]');const news=d.createElement('div');news.dataset.marketTags='nasdaq-list';news.className='central-widget-card__market-tags';news.innerHTML='<div class=\"us-board-news-row\"><span class=\"us-board-news-crop\">트럼프·아이젠코트 이란 문제 논의</span><time class=\"us-board-news-time\">16시간전</time></div><div class=\"us-board-news-row\"><span class=\"us-board-news-crop\">백악관 정보 평가 보고서 의회 제출</span><time class=\"us-board-news-time\">18시간전</time></div>';q.append(news);const samples=[];for(const market of ['us','kr'])for(const direction of ['up','down']){const group=d.createElement('div');group.className='gswr-group';group.dataset.market=market;group.dataset.direction=direction;for(const cls of ['gswr-strong','gswr-rank','gswr-rate']){const e=d.createElement('span');e.className=cls;e.dataset.direction=direction;e.textContent=direction;group.append(e)}d.body.append(group);samples.push({market,direction,colors:[...group.children].map(e=>getComputedStyle(e).color)});group.remove()}const measures=()=>{let m=[...d.querySelectorAll('[data-market-group-quotes]')].map(g=>({id:g.parentElement.dataset.centralWidgetId,sectorColors:samples,placement:g.parentElement.parentElement.dataset.portableWidgetSlot||'center',originalTitle:getComputedStyle(g.parentElement.querySelector(':scope > .central-widget-card__kospi-title')).display,originalBody:getComputedStyle(g.parentElement.querySelector(':scope > .central-widget-card__kospi-body')).display,cardWidth:g.parentElement.clientWidth,width:g.clientWidth,scroll:g.scrollWidth,height:g.parentElement.clientHeight,titleSize:getComputedStyle(g.querySelector('.gtp-market-group-title')).fontSize,priceSize:getComputedStyle(g.querySelector('.gtp-market-group-values strong')).fontSize,rateSize:getComputedStyle(g.querySelector('.gtp-market-group-values span')).fontSize,cells:[...g.children].map(c=>({name:c.dataset.marketGroupCell,rateColor:getComputedStyle(c.querySelector('.central-widget-card__kospi-change')).color,rateText:c.querySelector('.central-widget-card__kospi-change').textContent,width:Math.round(c.getBoundingClientRect().width),left:Math.round(c.getBoundingClientRect().left),right:Math.round(c.getBoundingClientRect().right),titleLeft:Math.round(c.querySelector('.gtp-market-group-title span').getBoundingClientRect().left),valueLeft:Math.round(c.querySelector('.gtp-market-group-values strong').getBoundingClientRect().left)}))}));d.getElementById('metrics').textContent=JSON.stringify(m,null,2)};requestAnimationFrame(()=>requestAnimationFrame(()=>{measures();const before=JSON.parse(d.getElementById('metrics').textContent);window.GaemiGTPWidgetDock.move('kospi-index','left');measures();const after=JSON.parse(d.getElementById('metrics').textContent);d.getElementById('metrics').textContent=JSON.stringify([...before,...after.filter(r=>r.id==='kospi-index')]);}));});</script></body></html>"
class Metrics(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.reading=False
        self.parts=[]
    def handle_starttag(self, tag, attrs):
        if tag=="pre" and dict(attrs).get("id")=="metrics": self.reading=True
    def handle_endtag(self, tag):
        if tag=="pre": self.reading=False
    def handle_data(self, data):
        if self.reading: self.parts.append(data)

def main():
    chrome=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        print("Market group browser test unavailable: no Chrome binary")
        return
    html=HTML
    for key, path in {"THEME":"frontend/theme/theme.css","DOCKCSS":"frontend/shell/center-chat/widget-dock/widget-dock.css","CATALOG":"frontend/widgets/catalog/catalog.js","DOCKJS":"frontend/shell/center-chat/widget-dock/widget-dock.js"}.items():
        html=html.replace("__"+key+"__", (ROOT/path).as_uri())
    with tempfile.TemporaryDirectory() as tmp:
        fixture=Path(tmp)/"fixture.html"
        fixture.write_text(html,encoding="utf-8")
        proc=subprocess.run([chrome,"--headless","--no-sandbox","--disable-gpu","--disable-dev-shm-usage","--disable-background-networking","--allow-file-access-from-files","--window-size=1920,1080","--virtual-time-budget=3000","--user-data-dir="+tmp+"/profile","--dump-dom",fixture.as_uri()],capture_output=True,text=True,timeout=60,check=True)
    parser=Metrics()
    parser.feed(proc.stdout)
    rows=json.loads("".join(parser.parts))
    print("Browser geometry:", json.dumps(rows,ensure_ascii=False))
    assert {r["id"] for r in rows}=={"us-10y","qqq","usdkrw","kospi-index","gold"}, rows
    assert {(r["id"],r["placement"]) for r in rows} >= {("kospi-index","right"),("kospi-index","left"),("usdkrw","right"),("qqq","center")}, rows
    for row in rows:
        for sample in row["sectorColors"]:
            expected="rgb(38, 166, 154)" if sample["direction"]=="up" else "rgb(239, 83, 80)"
            assert sample["colors"]==[expected]*3,sample
        assert row["width"]>=row["cardWidth"]-44 and row["scroll"]<=row["width"]+1, row
        assert row["originalTitle"] == row["originalBody"] == "none", row
        for cell in row["cells"]:
            assert abs(cell["titleLeft"]-cell["valueLeft"])<=1, cell
            assert cell["rateColor"]==("rgb(38, 166, 154)" if cell["rateText"].startswith("+") else "rgb(239, 83, 80)"), cell
        for left,right in zip(row["cells"],row["cells"][1:]):
            assert left["right"]<=right["left"], row
        assert row["titleSize"]=="21px" and row["priceSize"]==("15px" if row["placement"]=="center" else "16px") and row["rateSize"]=="21px", row
        assert row["height"]==(180 if row["id"]=="qqq" else 86), row
if __name__=="__main__":
    main()
