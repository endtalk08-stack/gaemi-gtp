"""Read-only candidate market-cap comparison for the domestic broadcast center.

Uses the existing read-only KIS account and existing ETF membership endpoints.
No quote service changes, publication, AI, trading, or persistent data writes.
"""
import datetime as dt, json, os, re, shlex, sys, time
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import auth, read, number
from zoneinfo import ZoneInfo
GROUPS = json.loads(r'''[{"id":"semiconductor","label":"반도체","n":2,"etf":"091160","old":["005930","000660"],"candidates":{"218410":"RFHIC","222800":"심텍","240810":"원익IPS","402490":"그린리소스","403870":"HPSP","036930":"주성엔지니어링","042700":"한미반도체","030530":"원익홀딩스","080220":"제주반도체","059090":"미코","094170":"동운아나텍","005930":"삼성전자","000660":"SK하이닉스"}},{"id":"electronics","label":"전자부품·디스플레이","n":3,"etf":null,"old":["009150","066570","011070"],"candidates":{"225190":"LK삼양","272290":"이녹스첨단소재","353200":"대덕전자","457600":"벡트로보틱스","464080":"에스오에스랩","009150":"삼성전기","066570":"LG전자","033240":"자화전자","011070":"LG이노텍","007660":"이수페타시스","095500":"미래나노텍","011230":"삼화전자","090460":"비에이치","060720":"KH바텍","052710":"아모텍","092300":"현우산업"}},{"id":"robotics","label":"로봇·자동화","n":3,"etf":"445290","old":["108490","277810","454910"],"candidates":{"108490":"로보티즈","209640":"와이제이링크","277810":"레인보우로보틱스","454910":"두산로보틱스","466100":"클로봇","471800":"에이엘로봇","475400":"씨메스로보틱스","058610":"에스피지"}},{"id":"automotive","label":"자동차·모빌리티","n":3,"etf":"091180","old":["005380","000270","012330"],"candidates":{"122350":"삼기","125490":"한라캐스트","126640":"화신정공","204320":"HL만도","212560":"네오오토","354320":"알멕","437730":"삼현","012330":"현대모비스","000270":"기아","048430":"유라테크","092200":"디아이씨","024740":"한일단조","005380":"현대차"}},{"id":"battery","label":"2차전지","n":2,"etf":"305720","old":["373220","006400"],"candidates":{"114190":"강원에너지","259630":"엠플러스","267320":"나인테크","373220":"LG에너지솔루션","378340":"필에너지","006400":"삼성SDI","003670":"포스코퓨처엠","086520":"에코프로"}},{"id":"software","label":"AI·소프트웨어","n":3,"etf":"0105D0","old":["018260","064400","307950"],"candidates":{"307950":"현대오토에버","402030":"코난테크놀로지","443670":"에스피소프트","480200":"인터엑스","486990":"노타","018260":"삼성에스디에스","064400":"LG씨엔에스","012030":"DB","0158J0":"제논","031820":"아이티센씨티에스","0007C0":"아크릴","0012G0":"다비오"}},{"id":"power","label":"전력·전기설비","n":4,"etf":"487240","old":["267260","010120","298040","015760"],"candidates":{"119850":"지엔씨에너지","178320":"서진시스템","229640":"LS에코에너지","267260":"HD현대일렉트릭","273940":"데스틴파워","298040":"효성중공업","388050":"지투파워","010120":"엘에스일렉트릭","015760":"한국전력공사","083650":"비에이치아이","006340":"대원전선","034020":"두산에너빌리티"}},{"id":"security","label":"사이버보안","n":2,"etf":null,"old":["053800","0091L0"],"candidates":{"150900":"파수AI","158430":"아톤","203650":"드림시큐리티","263860":"지니언스","356680":"엑스게이트","456010":"아이씨티케이","488280":"에스투더블유","053300":"한국정보인증","042510":"라온시큐어","067920":"이글루","054920":"한컴위드","053800":"안랩","0091L0":"엔키화이트햇","0015S0":"페스카로"}},{"id":"datacenter","label":"데이터센터 인프라","n":3,"etf":null,"old":["093320","000500","083450"],"candidates":{"119850":"지엔씨에너지","031820":"아이티센씨티에스","093320":"케이아이엔엑스","000500":"가온전선","083450":"GST"}},{"id":"nuclear","label":"원자력","n":2,"etf":"0098F0","old":["052690","034020"],"candidates":{"046120":"오르비텍","052690":"한전기술","034020":"두산에너빌리티"}},{"id":"holding","label":"지주회사","n":3,"etf":null,"old":["402340","034730","003550"],"candidates":{"402340":"SK스퀘어","0126Z0":"삼성에피스홀딩스","034730":"SK","030530":"원익홀딩스","009540":"HD한국조선해양","005490":"POSCO홀딩스","000150":"두산","086520":"에코프로","001430":"세아베스틸지주","010060":"OCI홀딩스","003550":"LG"}}]''')
for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line, comments=True):
        if "=" in part:
            name,value=part.split("=",1)
            if name in ("KIS_APP_KEY","KIS_APP_SECRET"):
                os.environ.setdefault(name,value)
credentials=auth()
observed={}
etfs={}
errors=[]
calls=0
def emit(key, value):
    print(key+"="+json.dumps(value,ensure_ascii=False,separators=(",",":")),flush=True)
def query(path,tr,params):
    global calls
    calls+=1
    try:
        return read(path,tr,params,credentials)
    finally:
        time.sleep(.8)
def ordinary(code,name):
    return bool(re.fullmatch(r"[0-9][A-Z0-9]{5}",code) and isinstance(name,str) and name.strip() and not re.search(r"(?:우[BC]?|우선주|스팩|SPAC)$",name,re.I))
for group in GROUPS:
    fund=group["etf"]
    if not fund:continue
    try:
        data=query("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":fund,"FID_COND_SCR_DIV_CODE":"11216"})
        members={}
        for r in data.get("output2",[]):
            code=str(r.get("stck_shrn_iscd") or "").strip()
            name=r.get("hts_kor_isnm")
            cap=number(r.get("hts_avls"))
            if ordinary(code,name) and cap is not None and cap>0:
                members[code]={"code":code,"name":name,"cap":cap,"source":"KIS ETF 구성","weight":number(r.get("etf_cnfg_issu_rlim"))}
                observed.setdefault(code,members[code])
        etfs[group["id"]]=members
        if len(members)<group["n"]:errors.append({"group":group["id"],"error":"ETF rows insufficient"})
    except Exception as e:
        errors.append({"group":group["id"],"error":type(e).__name__})
for group in GROUPS:
    for code,name in group["candidates"].items():
        if code in observed:continue
        try:
            data=query("/uapi/domestic-stock/v1/quotations/inquire-price","FHKST01010100",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":code})
            row=data.get("output") or {}
            cap=number(row.get("hts_avls"))
            returned=str(row.get("stck_shrn_iscd") or code).strip()
            if returned!=code or not cap or cap<=0:
                errors.append({"code":code,"name":name,"error":"cap_missing_or_symbol_mismatch"});continue
            observed[code]={"code":code,"name":name,"cap":cap,"source":"KIS 현재가"}
        except Exception as e:
            errors.append({"code":code,"name":name,"error":type(e).__name__})
for group in GROUPS:
    registered=[observed[c] for c in group["candidates"] if c in observed]
    members=list(etfs.get(group["id"],{}).values())
    registered.sort(key=lambda x:(-x["cap"],x["code"]))
    members.sort(key=lambda x:(-x["cap"],x["code"]))
    emit("CAP_GROUP",{"label":group["label"],"slots":group["n"],"registered_count":len(registered),"expected_registered":len(group["candidates"]),"registered_top":registered[:max(6,group["n"])],"etf_count":len(members),"etf_top":members[:6]})
emit("CAP_RESULT",{"as_of":dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),"calls":calls,"unique_verified":len(observed),"errors":errors,"writes":0})
