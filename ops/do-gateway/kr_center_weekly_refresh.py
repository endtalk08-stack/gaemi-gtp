"""Weekly, after-close domestic representative universe refresh; read-only quotes, one atomic local manifest.
The universe is the verified Korean company registry, our static taxonomy, and the original
approved center slots. ETF API memberships provide cached-cap lookups, not new classification.
No AI, trading, publications, service restart, or extra streaming requests.
"""
import datetime as dt,json,math,os,re,shlex,sys,tempfile,time
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import auth,read,number,kr_phase
from backend.providers.kiwoom_kr_sectors import CENTER_REP_PATH,center_representatives,unified_fixed_quotes
from backend.us_news_shared import read_r2_json
BASE=json.loads(r'''[{"id":"semiconductor","label":"반도체","n":2,"etf":"091160","legacy":{"005930":"삼성전자","000660":"SK하이닉스"}},{"id":"electronics","label":"전자부품·디스플레이","n":3,"etf":null,"legacy":{"009150":"삼성전기","066570":"LG전자","011070":"LG이노텍"}},{"id":"robotics","label":"로봇·자동화","n":3,"etf":"445290","legacy":{"108490":"로보티즈","277810":"레인보우로보틱스","454910":"두산로보틱스"}},{"id":"automotive","label":"자동차·모빌리티","n":3,"etf":"091180","legacy":{"005380":"현대차","000270":"기아","012330":"현대모비스"}},{"id":"battery","label":"2차전지","n":2,"etf":"305720","legacy":{"373220":"LG에너지솔루션","006400":"삼성SDI"}},{"id":"software","label":"AI·소프트웨어","n":3,"etf":"0105D0","legacy":{"307950":"현대오토에버","018260":"삼성에스디에스","064400":"LG씨엔에스"}},{"id":"power","label":"전력·전기설비","n":4,"etf":"487240","legacy":{"267260":"HD현대일렉트릭","298040":"효성중공업","010120":"엘에스일렉트릭","015760":"한국전력공사"}},{"id":"security","label":"사이버보안","n":2,"etf":null,"legacy":{"053800":"안랩","0091L0":"엔키화이트햇"}},{"id":"datacenter","label":"데이터센터 인프라","n":3,"etf":null,"legacy":{"093320":"케이아이엔엑스","000500":"가온전선","083450":"GST"}},{"id":"nuclear","label":"원자력","n":2,"etf":"0098F0","legacy":{"052690":"한전기술","034020":"두산에너빌리티"}},{"id":"holding","label":"지주회사","n":3,"etf":null,"legacy":{"402340":"SK스퀘어","034730":"SK","003550":"LG"}}]''')
KST=ZoneInfo("Asia/Seoul")
def emit(key,val):print(key+"="+json.dumps(val,ensure_ascii=False,separators=(",",":")),flush=True)
def main():
    now=dt.datetime.now(KST)
    if now.weekday()!=4 or now.hour<20:
        raise RuntimeError("outside_weekly_after_close_window")
    before=center_representatives()
    if before and before["as_of"][:10]==now.date().isoformat():
        emit("CAP_WEEKLY_NOOP",{"reason":"already_selected_today","as_of":before["as_of"]});return
    registry=read_r2_json("private/broadcast-popular/kr-company-profiles.json")
    if not registry.get("ok") or len(registry.get("items",{}))<100:raise RuntimeError("registry_incomplete")
    static=json.loads(Path("/opt/gaemigtp-news/app/backend/data/stock_sector_theme.json").read_text(encoding="utf-8"))
    known={s["ticker"]:{"name":s["name_ko"],"sector":s["primary_sector_id"],"themes":s.get("theme_ids",[])} for s in static.get("stocks",[]) if s.get("market")=="KR" and s.get("kind")=="stock"}
    for code,s in registry["items"].items():
        known.setdefault(code,{"name":s.get("name"),"sector":s.get("sector_id"),"themes":s.get("theme_ids",[])})
    legacy_owner={c:g["id"] for g in BASE for c in g["legacy"]}
    def ordinary(c,n):
        return bool(re.fullmatch(r"[0-9][A-Z0-9]{5}",c) and isinstance(n,str) and n.strip() and not re.search(r"(?:우[BC]?|우선주|스팩|SPAC)$",n,re.I))
    candidates={}
    for g in BASE:
        gid=g["id"]; pool=dict(g["legacy"])
        for code,p in known.items():
            n,sector,themes=p["name"],p["sector"],p["themes"]
            if not ordinary(code,n) or (code in legacy_owner and legacy_owner[code]!=gid):continue
            match=sector==gid or (gid=="holding" and sector!="finance" and "holding" in themes) or (gid=="datacenter" and any(x in themes for x in ("ai_datacenter","dc_backup_power","edge_dc","hyperscale")))
            if match:pool[code]=n
        candidates[gid]=pool
    want={code for pool in candidates.values() for code in pool}
    if len(want)>200:raise RuntimeError("weekly_candidate_cap_exceeded")
    for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if "=" in part:
                k,v=part.split("=",1)
                if k in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(k,v)
    credentials=auth();caps={};calls=0
    def query(path,tr,params):
        nonlocal calls
        calls+=1
        try:return read(path,tr,params,credentials)
        finally:time.sleep(.8)
    for g in BASE:
        if not g["etf"]:continue
        try:
            data=query("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":g["etf"],"FID_COND_SCR_DIV_CODE":"11216"})
            for row in data.get("output2",[]):
                code=str(row.get("stck_shrn_iscd") or "").strip()
                cap=number(row.get("hts_avls"))
                if code in want and cap and cap>0:caps.setdefault(code,(cap,"KIS ETF 구성"))
        except Exception:pass  # fall back to the same broker's direct cap read
    for code in sorted(want-caps.keys()):
        data=query("/uapi/domestic-stock/v1/quotations/inquire-price","FHKST01010100",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":code})
        row=data.get("output") or {};cap=number(row.get("hts_avls"))
        if str(row.get("stck_shrn_iscd") or code).strip()!=code or not cap or cap<=0:raise RuntimeError("candidate_cap_missing:"+code)
        caps[code]=(cap,"KIS 현재가")
    if set(caps)!=want:raise RuntimeError("candidate_caps_incomplete")
    selected=set();rows=[]
    for g in BASE:
        pool=candidates[g["id"]]
        eligible=sorted((c for c in pool if c not in selected),key=lambda c:(-caps[c][0],c))
        members=eligible[:g["n"]]
        if len(members)!=g["n"]:raise RuntimeError("group_incomplete:"+g["id"])
        rows.append({"label":g["label"],"stocks":[{"ticker":c,"name":pool[c],"market_cap":caps[c][0],"source":caps[c][1]} for c in members]})
        selected.update(members)
    manifest={"version":1,"as_of":now.isoformat(),"session_date":kr_phase(now)[1],"universe":"registered_kr_primary_sector_and_legacy_group_members","groups":rows}
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=CENTER_REP_PATH.parent,prefix=".kr-center-reps-",delete=False) as f:
            tmp=Path(f.name);json.dump(manifest,f,ensure_ascii=False,separators=(",",":"))
        if center_representatives(tmp)!=manifest:raise RuntimeError("invalid_manifest")
        quotes=unified_fixed_quotes(credentials=credentials,symbols=selected)
        if set(quotes)!=selected:raise RuntimeError("preflight_missing_live_quote")
        if center_representatives()!=before:raise RuntimeError("selection_changed_during_refresh")
        os.chmod(tmp,0o644);os.replace(tmp,CENTER_REP_PATH)
        assert center_representatives()==manifest
        old={s["ticker"] for g in (before or {}).get("groups",[]) for s in g["stocks"]}
        emit("CAP_WEEKLY_VERIFIED",{"as_of":manifest["as_of"],"groups":len(rows),"count":len(selected),"caps_verified":len(caps),"calls":calls+1,"added":sorted(selected-old),"removed":sorted(old-selected),"group_stocks":[{"label":g["label"],"stocks":[s["ticker"] for s in g["stocks"]]} for g in rows]})
    finally:
        if tmp:tmp.unlink(missing_ok=True)
if __name__=="__main__":main()
