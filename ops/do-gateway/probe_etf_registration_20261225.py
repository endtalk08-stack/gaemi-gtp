"""Read-only one-shot KIS ETF batch and marketcap registration verification."""
import json,os,shlex,sys,time,urllib.parse,urllib.request,math
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.kis_night_futures_feed import get_access_token,REST_BASE
def emit(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def num(v):
    try:
        x=float(str(v).replace(",",""));return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None
# Existing credential path and shared token helper; never emit credentials.
try:
    for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if "=" in part:
                name,value=part.split("=",1)
                if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,value)
except (OSError,ValueError):pass
key,secret=os.getenv("KIS_APP_KEY","").strip(),os.getenv("KIS_APP_SECRET","").strip()
if not key or not secret:emit("KIS_ERROR","credentials_unavailable");raise SystemExit(0)
try:token=get_access_token(key,secret)
except Exception as exc:emit("KIS_ERROR",type(exc).__name__);raise SystemExit(0)
def query(path,tr,params):
    req=urllib.request.Request(REST_BASE+path+"?"+urllib.parse.urlencode(params),headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":tr,"custtype":"P"})
    try:
        with urllib.request.urlopen(req,timeout=8) as r:return json.load(r)
    except Exception as e:return {"error":type(e).__name__}
    finally:time.sleep(.7)


codes=("091160","0105D0","445290","487240","0098F0","305720","091180","0115D0","463250","266420","102970","091170","0008T0","117460","139220","138530","266360")
params={}
for i,sym in enumerate(codes,1):params.update({f"FID_COND_MRKT_DIV_CODE_{i}":"J",f"FID_INPUT_ISCD_{i}":sym})
d=query("/uapi/domestic-stock/v1/quotations/intstock-multprice","FHKST11300006",params)
emit("KR_BATCH",{"result":d.get("rt_cd"),"error":d.get("error"),"rows":[{k:x.get(k) for k in ("inter_shrn_iscd","inter_kor_isnm","inter2_prpr","prdy_ctrt","prdy_vrss_sign","inter2_prdy_clpr")} for x in d.get("output",[])]})
groups={"XLK":["AAPL","MSFT","NVDA","AVGO","AMD","MU","CSCO","PLTR","PANW","INTC","TXN","IBM","CRWD","ANET","AMAT","ORCL","LRCX","APH","KLAC","ADI","QCOM","MRVL","STX","WDC","ACN"],"XLV":["LLY","JNJ","ABBV","MRK","UNH","TMO","AMGN","GILD","ABT","ISRG","PFE","DHR","VRTX","MCK","BMY","MDT","REGN","SYK","CVS","MRNA","ELV","HCA","CI","COR","BSX"],"XLF":["BRK.B","JPM","V","MA","BAC","WFC","GS","MS","C","BLK","AXP","SCHW","SPGI","PGR","CB","CME","COF","ICE","MRSH","BNY","BX","USB","PNC","TRV","AJG"],"XLY":["AMZN","TSLA","HD","MCD","TJX","LOW","SBUX","BKNG","MAR","HLT","ABNB","RCL","GM","ORLY","DASH","ROST","CVNA","F","AZO","CMG","GRMN","YUM","NKE","EBAY","CCL"],"XLC":["META","GOOGL","GOOG","APP","T","NFLX","VZ","TMUS","DIS","CMCSA","TTWO","LYV","FOXA","OMC","CHTR","RDDT","ECHO","TKO","NWSA","FOX","SKYD","NWS"],"XLI":["GE","RTX","CAT","GEV","UNP","DE","ETN","BA","LMT","UBER","ADP","PH","PWR","HWM","GD","MMM","CSX","EMR","WM","TT","UPS","JCI","NOC","CTAS","NSC"],"XLP":["WMT","COST","PG","KO","PM","PEP","MO","CL","MDLZ","TGT","MNST","KMB","KDP","VYLR","SYY","KR","DG","CASY","ADM","DLTR","EL","CHD","HSY","KHC","STZ"],"XLE":["XOM","CVX","COP","VLO","PSX","WMB","MPC","EOG","SLB","TRGP","KMI","LNG","OKE","DVN","BKR","OXY","FANG","EQT","HAL","EXE","TPL","APA"],"XLU":["NEE","SO","DUK","CEG","AEP","D","SRE","XEL","ETR","VST","EXC","ED","WEC","PEG","PCG","AWK","AEE","DTE","ATO","CNP","ES","PPL","EIX","FE","NRG"],"XLRE":["WELL","PLD","EQIX","AMT","SPG","VTR","VMRK","DLR","O","PSA","CBRE","CCI","IRM","EXR","VICI","SBAC","ESS","KIM","HST","INVH","DOC","MAA","WY","CSGP","REG"],"XLB":["LIN","NEM","NUE","MLM","SHW","STLD","ECL","VMC","FCX","APD","PPG","CRH","PKG","SW","IFF","AMCR","DOW","BALL","CF","IP","AVY","LYB","ALB"],"SOXX":["AVGO","AMD","MU","INTC","NVDA","MRVL","NXPI","MPWR","ADI","TXN","KLAC","QCOM","LRCX","AMAT","SKHY","TSM","MCHP","TER","ALAB","ON","ASML","ENTG","CBRS","MTSI","CRDO"],"XBI":["ORKA","ALKS","TWST","NTRA","TVTX","ERAS","RYTM","SYRE","UTHR","MRNA","HALO","PTGX","INSM","ABBV","BIIB","REGN","DNTH","RVMD","BBIO","AMGN","KOD","NBIX","KRYS","MDGL","EXEL"],"IGV":["PLTR","PANW","CRWD","ORCL","MSFT","FTNT","CRM","NOW","SNPS","ADBE","CDNS","INTU","DDOG","ADSK","ROP","TTWO","WDAY","ZS","FFIV","MSTR","RBRK","ZM","PTC","TEAM","U"],"CIBR":["CSCO","AVGO","PANW","NET","CRWD","FTNT","ZS","OKTA","FFIV","RBRK","ANET","DDOG","NTAP","IBM","GEN","CHKP","AKAM","LDOS","FROG","DT","GOOGL","MSFT","INFY","ACN"],"IYZ":["CSCO","SPCX","ANET","VZ","T","CMCSA","MSI","LITE","TMUS","CHTR","UI","ECHO","VIAV","TIGO","CIEN","GSAT","ASTS","VSAT","AAOI","LBTYA","LBTYK"],"FDN":["META","AMZN","SPCX","CSCO","GOOGL","ORCL","ANET","NFLX","GOOG","NET","CRM","BKNG","SNOW","ABNB","DDOG","DASH","CVNA","RBLX","PYPL","CIEN","VEEV","EBAY","OKTA","WDAY","CPRT"],"UFO":["SPCX","RKLB","ASTS","ECHO","TRMB","SIRI","GRMN","VSAT","GSAT","PL","LHX","BA","RTX","NOC","LMT","FLY","HONA","LUNR","HAWK","RDW","CMCSA"],"XRT":["KMX","REAL","ANF","CASY","CVNA","GPI","AMZN","SAH","DG","CPNG","OLLI","CHWY","DLTR","TJX","TSCO","EYE","ROST","PAG","KR","BURL","ABG","LAD","AN","CART","BOOT"],"DRIV":["MSFT","TSLA","QCOM","GOOGL","NVDA","GM","INTC","NXPI","SWKS","WAB","COHR","ATI","ITT","BE","F"],"AWAY":["BKNG","ABNB","MMYT","EXPE","NAVN","UBER","TRIP","AGYS","LYFT","SABR","TRVG","AGPXX"],"VOLT":["APH","PWR","BELFB","NEE","ETN","HUBB","POWL","AEP","ET","IDA","OGE","GEV","ETR","NVT","BE","NI","WMB","XEL","AEIS","JCI","SO","CAT","KGS"]}
rows={}
for ex in ("NAS","NYS","AMS"):
    seen=set();keyb="";cont=""
    for i in range(10):
        params={"EXCD":ex,"VOL_RANG":"0","KEYB":keyb,"AUTH":""}
        req=urllib.request.Request(REST_BASE+"/uapi/overseas-stock/v1/ranking/market-cap?"+urllib.parse.urlencode(params),headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":"HHDFS76350100","custtype":"P","tr_cont":cont})
        try:
            with urllib.request.urlopen(req,timeout=8) as rr:
                d=json.load(rr);more=rr.headers.get("tr_cont","")
        except Exception as exc:emit("CAP_ERROR",{"exchange":ex,"error":type(exc).__name__});break
        finally:time.sleep(.7)
        z=d.get("output2") or [];meta=d.get("output1") or {}
        seq=tuple(x.get("symb") for x in z)
        emit("CAP_PAGE",{"ex":ex,"page":i+1,"result":d.get("rt_cd"),"n":len(z),"more":more,"metadata_keys":list(meta),"rank_range":[z[0].get("rank"),z[-1].get("rank")] if z else [],"first":z[0].get("symb") if z else None})
        if not z or seq in seen:break
        seen.add(seq)
        for row in z:
            sym=str(row.get("symb","")).strip()
            cap=num(row.get("tomv")) or num(row.get("mcap"))
            if sym and cap and cap>0:
                rows[sym]={"symbol":sym,"exchange":ex,"cap":cap,"name":row.get("name"),"rate":num(row.get("rate")),"price":num(row.get("last"))}
        if more not in ("M","F"):break
        keyb=str(meta.get("keyb") or meta.get("next_key") or "");cont="N"
    if ex=="AMS" and not seen:continue
for sym,hold in groups.items():
    matched=[rows[x] for x in hold if x in rows]
    matched.sort(key=lambda x:x["cap"],reverse=True)
    emit("REGISTERED_CANDIDATES",{"etf":sym,"matches":len(matched),"candidates":matched[:10]})
