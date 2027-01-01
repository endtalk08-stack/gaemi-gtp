"""Read-only ETF candidate holdings, one-time verification. No quote loops or operational writes."""
import sys,json,urllib.request,urllib.error,time,gzip,base64,hashlib,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key:print("ETF_HOLD_STOP=missing_key");sys.exit(0)
symbols=["NASDAQ:SOXX","NASDAQ:SMH","AMEX:XLK","AMEX:XLF","AMEX:XLV","AMEX:XLE","AMEX:GDX","AMEX:XLP","CBOE:DRAM","AMEX:XLI","AMEX:KRE","AMEX:XBI","AMEX:XLU","AMEX:XLY","CBOE:IGV","AMEX:XLC","AMEX:VGT","AMEX:XLB","AMEX:KWEB","NASDAQ:IBB","AMEX:IYR","NASDAQ:BUG","AMEX:GDXJ","NASDAQ:CIBR","AMEX:XOP","AMEX:XRT","AMEX:VNQ","CBOE:ARKK","AMEX:XLRE","NASDAQ:KBWB","CBOE:MAGS","AMEX:IYW","AMEX:COPX","AMEX:SCHH","AMEX:KBE","AMEX:XHB","CBOE:ITB","AMEX:IHI","AMEX:BAI","AMEX:XME","NASDAQ:GRID","AMEX:HACK","CBOE:ITA","AMEX:URA","CBOE:ARKG","AMEX:VFH","AMEX:FDN","CBOE:PAVE","AMEX:VHT","AMEX:SHLD","AMEX:SIL","AMEX:IGM","AMEX:OIH","NASDAQ:AIQ","AMEX:VDE","AMEX:AMLP","AMEX:SILJ","AMEX:REET","AMEX:KIE","AMEX:THRO","AMEX:USRT","AMEX:VOX","AMEX:XAR","NASDAQ:IGF","AMEX:IYH","AMEX:JETS","NASDAQ:AIRR","NASDAQ:ICLN","AMEX:IYE","AMEX:VPU","NASDAQ:EUFN","AMEX:GNR","AMEX:IHF","AMEX:VDC","AMEX:VIS","AMEX:NLR","AMEX:IYC","NASDAQ:JTEK","AMEX:DFAR","CBOE:IYZ","AMEX:IYK","AMEX:ARTY","AMEX:FENY","AMEX:FCOM","AMEX:VCR","AMEX:RSPS","AMEX:FUTY","AMEX:IXP","AMEX:FSTA","NASDAQ:VOLT","AMEX:UTES","AMEX:FDIS","AMEX:KXI","AMEX:RSPD","AMEX:RXI","AMEX:IDU","AMEX:FXU","AMEX:GXPC","NASDAQ:PBCS","NASDAQ:TRUC","AMEX:RSPC","AMEX:IAI","NASDAQ:PPH","AMEX:XHE","AMEX:SLX","NYSE:TPYP","CBOE:IYT","AMEX:BOAT","NASDAQ:FTXG","NASDAQ:PHO","AMEX:FCG","AMEX:TAN","NASDAQ:SKYY","NASDAQ:BOTZ","AMEX:LIT","AMEX:VEGI","NASDAQ:WOOD","CBOE:REM","NASDAQ:ICOP","NASDAQ:COPJ","NASDAQ:COPP"]
HEAD={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0"}
out=[];errs=[];calls=0
started=time.monotonic()
for sym in symbols:
    if time.monotonic()-started>280:errs.append([sym,"time_cap"]);break
    try:
        url="https://api.tradingviewapi.com/api/etf/"+urllib.parse.quote(sym,safe=":")+"?limit=100"
        req=urllib.request.Request(url,headers=HEAD);calls+=1
        with urllib.request.urlopen(req,timeout=12) as r:payload=json.load(r)
        data=payload.get("data") or {}
        hs=data.get("holdings") or []
        if not payload.get("success") or not isinstance(hs,list):raise ValueError("invalid_response")
        out.append({"symbol":sym,"count":data.get("holdings_count"),"asof":data.get("as_of") or data.get("holdings_as_of") or data.get("holdings_date"),"holdings":hs})
    except urllib.error.HTTPError as e:
        errs.append([sym,e.code])
        if e.code in (401,402,403,429):break
    except Exception as e:errs.append([sym,type(e).__name__])
    time.sleep(.25)
raw=json.dumps(out,ensure_ascii=False,separators=(",",":")).encode()
enc=base64.b64encode(gzip.compress(raw,compresslevel=9)).decode()
print("ETF_HOLD_SUMMARY="+json.dumps({"requested":len(symbols),"calls":calls,"returned":len(out),"errors":errs,"sha256":hashlib.sha256(raw).hexdigest(),"chunks":(len(enc)+6999)//7000}),flush=True)
for i in range(0,len(enc),7000):print("ETF_HOLD_DATA="+str(i//7000)+":"+enc[i:i+7000],flush=True)
