"""Read-only production center selection verification using the existing origin TLS certificate."""
import datetime as dt,hashlib,http.client,json,socket,ssl,time
from pathlib import Path
EXPECTED=json.loads(r'''[{"label":"반도체","stocks":["005930","000660"]},{"label":"전자부품·디스플레이","stocks":["009150","066570","011070"]},{"label":"로봇·자동화","stocks":["277810","108490","454910"]},{"label":"자동차·모빌리티","stocks":["005380","000270","012330"]},{"label":"2차전지","stocks":["373220","006400"]},{"label":"AI·소프트웨어","stocks":["018260","307950","064400"]},{"label":"전력·전기설비","stocks":["010120","298040","267260","015760"]},{"label":"사이버보안","stocks":["053800","0091L0"]},{"label":"데이터센터 인프라","stocks":["000500","093320","083450"]},{"label":"원자력","stocks":["034020","052690"]},{"label":"지주회사","stocks":["402340","034730","005490"]}]''')
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=10),server_hostname=self.host)
def get():
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=40,context=ctx)
    try:
        c.request("GET","/market/us-industries?view=kr-etf-ranks",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse();return r.status,json.loads(r.read(2000000))
    finally:c.close()
for _ in range(5):
    try:
        status,d=get()
        rows=[{"label":g["label"],"stocks":[s["ticker"] for s in g["stocks"]]} for g in d.get("fixed_groups",[])]
        quotes=d.get("fixed_quotes",{})
        codes={c for g in EXPECTED for c in g["stocks"]}
        good=status==200 and rows==EXPECTED and set(quotes)==codes and not d.get("dashboard_stale") and all(isinstance(q.get("change_pct"),(int,float)) and q.get("price",0)>0 for q in quotes.values())
        report={"http":status,"groups":len(rows),"quotes":len(quotes),"match":rows==EXPECTED,"source":d.get("fixed_quotes_source"),"as_of":d.get("fixed_quotes_as_of"),"selection_as_of":d.get("fixed_selection_as_of"),"posco":quotes.get("005490"),"lg_present":"003550" in quotes,"market_count":d.get("sector_count")}
        print("CENTER_CAP_VERIFY="+json.dumps(report,ensure_ascii=False),flush=True)
        if good:
            stamp=dt.datetime.fromisoformat(d["fixed_quotes_as_of"])
            if abs((dt.datetime.now(dt.timezone.utc)-stamp).total_seconds())<120:
                print("CENTER_CAP_VERIFIED",flush=True);break
    except Exception as e:print("CENTER_CAP_VERIFY_ERROR="+type(e).__name__,flush=True)
    time.sleep(5)
else:raise RuntimeError("center selection not verified")
