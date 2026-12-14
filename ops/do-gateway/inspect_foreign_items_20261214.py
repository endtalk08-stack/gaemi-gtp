"""Read-only: list Reuters own-news items and FinancialJuice wire items that look foreign (India, Japan, South Africa...). No writes."""
import json,pathlib,re,sys
APP="/opt/gaemigtp-news/app";sys.path.insert(0,APP)
from backend.us_reuters_own_news import us_related,FOREIGN
KO=r"(?:인도|일본|남아공|남아프리카|중국|홍콩|한국|대만|호주|뉴질랜드|캐나다|멕시코|브라질|유럽|유로존|영국|독일|프랑스|이탈리아|스페인|벨기에|핀란드|러시아|튀르키예|터키|사우디|아시아|싱가포르|인도네시아|필리핀|베트남|태국|말레이시아|콜롬비아|베네수엘라|칠레|페루|아르헨티나|스위스|스웨덴|노르웨이|폴란드)"
def slug(u):
    m=re.search(r":0-([a-z0-9-]+)/?$",u or "");return m.group(1).replace("-"," ") if m else ""
r=json.loads(pathlib.Path("/var/lib/gaemigtp-news/us-reuters-own-news-state.json").read_text())
print("REUTERS_TOTAL="+str(len(r.get("items",[]))),flush=True)
for it in r.get("items",[]):
    s=slug(it.get("url"));txt=(it.get("keyword","")+" "+it.get("summary",""))
    print("REUTERS="+json.dumps({"id":it.get("id"),"pub":it.get("published_at"),"cat":it.get("category"),"kw":it.get("keyword"),"slug":s,"us_related_slug":us_related(s) if s else None,"ko_foreign":bool(re.search(KO,txt)),"sum":it.get("summary","")[:120],"markets":it.get("markets")},ensure_ascii=False),flush=True)
m=json.loads(pathlib.Path("/var/lib/gaemigtp-news/us-macro-news-state.json").read_text())
items=m.get("items",[]);print("MACRO_TOTAL="+str(len(items))+" KEYS="+json.dumps(sorted(items[0].keys()) if items else []),flush=True)
n=0
for it in items:
    if it.get("source")!="FinancialJuice":continue
    t=str(it.get("title_en") or "");k=str(it.get("title",""))+" "+str(it.get("keyword",""))+" "+str(it.get("summary",""))
    if re.search(FOREIGN,t,re.I) or re.search(KO,k):
        n+=1;print("WIRE="+json.dumps({"id":it.get("id"),"pub":it.get("published_at"),"title":it.get("title"),"orig":t[:140],"kw":it.get("keyword"),"rc":it.get("rule_category"),"cat":it.get("category")},ensure_ascii=False),flush=True)
print("WIRE_FOREIGN="+str(n),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
