"""Read-only exact session ETF turnover check, no orders or operational writes."""
import sys,os,shlex,json,time,urllib.error,gzip,base64,hashlib
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import auth,read
try:
 for line in Path('/var/lib/gaemigtp-news/kis.env').read_text().splitlines():
    for part in shlex.split(line,comments=True):
      if '=' in part:
        name,value=part.split('=',1)
        if name in ('KIS_APP_KEY','KIS_APP_SECRET'):os.environ.setdefault(name,value)
except (OSError,ValueError):pass
try:credentials=auth()
except Exception as e:print("ETF_TURN_STOP="+type(e).__name__);sys.exit(0)
ids=[["AMEX:COPX","US","COPX","AMS"],["AMEX:FCG","US","FCG","AMS"],["AMEX:FDN","US","FDN","AMS"],["AMEX:GDX","US","GDX","AMS"],["AMEX:GDXJ","US","GDXJ","AMS"],["AMEX:GXPC","US","GXPC","AMS"],["AMEX:HACK","US","HACK","AMS"],["AMEX:IAI","US","IAI","AMS"],["AMEX:IHF","US","IHF","AMS"],["AMEX:IHI","US","IHI","AMS"],["AMEX:IYR","US","IYR","AMS"],["AMEX:JETS","US","JETS","AMS"],["AMEX:KBE","US","KBE","AMS"],["AMEX:KIE","US","KIE","AMS"],["AMEX:KRE","US","KRE","AMS"],["AMEX:LIT","US","LIT","AMS"],["AMEX:NLR","US","NLR","AMS"],["AMEX:OIH","US","OIH","AMS"],["AMEX:SCHH","US","SCHH","AMS"],["AMEX:SIL","US","SIL","AMS"],["AMEX:SILJ","US","SILJ","AMS"],["AMEX:SLX","US","SLX","AMS"],["AMEX:TAN","US","TAN","AMS"],["AMEX:URA","US","URA","AMS"],["AMEX:USRT","US","USRT","AMS"],["AMEX:VNQ","US","VNQ","AMS"],["AMEX:XAR","US","XAR","AMS"],["AMEX:XBI","US","XBI","AMS"],["AMEX:XHB","US","XHB","AMS"],["AMEX:XHE","US","XHE","AMS"],["AMEX:XLB","US","XLB","AMS"],["AMEX:XLC","US","XLC","AMS"],["AMEX:XLE","US","XLE","AMS"],["AMEX:XLF","US","XLF","AMS"],["AMEX:XLI","US","XLI","AMS"],["AMEX:XLK","US","XLK","AMS"],["AMEX:XLP","US","XLP","AMS"],["AMEX:XLRE","US","XLRE","AMS"],["AMEX:XLU","US","XLU","AMS"],["AMEX:XLV","US","XLV","AMS"],["AMEX:XLY","US","XLY","AMS"],["AMEX:XME","US","XME","AMS"],["AMEX:XOP","US","XOP","AMS"],["AMEX:XRT","US","XRT","AMS"],["CBOE:IGV","US","IGV","AMS"],["CBOE:ITA","US","ITA","AMS"],["CBOE:ITB","US","ITB","AMS"],["CBOE:IYT","US","IYT","AMS"],["CBOE:IYZ","US","IYZ","AMS"],["CBOE:PAVE","US","PAVE","AMS"],["KRX:0005D0","KR","0005D0","KRX"],["KRX:0008T0","KR","0008T0","KRX"],["KRX:0080G0","KR","0080G0","KRX"],["KRX:0098F0","KR","0098F0","KRX"],["KRX:0105D0","KR","0105D0","KRX"],["KRX:0115D0","KR","0115D0","KRX"],["KRX:0117V0","KR","0117V0","KRX"],["KRX:0148J0","KR","0148J0","KRX"],["KRX:0207G0","KR","0207G0","KRX"],["KRX:0209D0","KR","0209D0","KRX"],["KRX:091160","KR","091160","KRX"],["KRX:091170","KR","091170","KRX"],["KRX:091180","KR","091180","KRX"],["KRX:091220","KR","091220","KRX"],["KRX:102960","KR","102960","KRX"],["KRX:102970","KR","102970","KRX"],["KRX:117460","KR","117460","KRX"],["KRX:117680","KR","117680","KRX"],["KRX:117700","KR","117700","KRX"],["KRX:139220","KR","139220","KRX"],["KRX:140700","KR","140700","KRX"],["KRX:140710","KR","140710","KRX"],["KRX:143860","KR","143860","KRX"],["KRX:157490","KR","157490","KRX"],["KRX:157500","KR","157500","KRX"],["KRX:228790","KR","228790","KRX"],["KRX:228800","KR","228800","KRX"],["KRX:228810","KR","228810","KRX"],["KRX:244580","KR","244580","KRX"],["KRX:266360","KR","266360","KRX"],["KRX:266390","KR","266390","KRX"],["KRX:266410","KR","266410","KRX"],["KRX:266420","KR","266420","KRX"],["KRX:300640","KR","300640","KRX"],["KRX:300950","KR","300950","KRX"],["KRX:305720","KR","305720","KRX"],["KRX:314700","KR","314700","KRX"],["KRX:329200","KR","329200","KRX"],["KRX:363580","KR","363580","KRX"],["KRX:364980","KR","364980","KRX"],["KRX:365000","KR","365000","KRX"],["KRX:377990","KR","377990","KRX"],["KRX:385510","KR","385510","KRX"],["KRX:395290","KR","395290","KRX"],["KRX:396500","KR","396500","KRX"],["KRX:421320","KR","421320","KRX"],["KRX:445290","KR","445290","KRX"],["KRX:449450","KR","449450","KRX"],["KRX:461950","KR","461950","KRX"],["KRX:462010","KR","462010","KRX"],["KRX:462900","KR","462900","KRX"],["KRX:463250","KR","463250","KRX"],["KRX:466920","KR","466920","KRX"],["KRX:466930","KR","466930","KRX"],["KRX:476800","KR","476800","KRX"],["KRX:487240","KR","487240","KRX"],["KRX:494670","KR","494670","KRX"],["NASDAQ:BOTZ","US","BOTZ","NAS"],["NASDAQ:BUG","US","BUG","NAS"],["NASDAQ:CIBR","US","CIBR","NAS"],["NASDAQ:COPJ","US","COPJ","NAS"],["NASDAQ:COPP","US","COPP","NAS"],["NASDAQ:IBB","US","IBB","NAS"],["NASDAQ:ICOP","US","ICOP","NAS"],["NASDAQ:KBWB","US","KBWB","NAS"],["NASDAQ:PHO","US","PHO","NAS"],["NASDAQ:SKYY","US","SKYY","NAS"],["NASDAQ:SMH","US","SMH","NAS"],["NASDAQ:SOXX","US","SOXX","NAS"],["NASDAQ:WOOD","US","WOOD","NAS"],["NYSE:TPYP","US","TPYP","NYS"]]
out=[];errs=[];calls=0;start=time.monotonic()
for symbol,market,ticker,exchange in ids:
 if time.monotonic()-start>275:errs.append([symbol,"time_cap"]);break
 try:
    calls+=1
    if market=="US":
      d=read("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",{"AUTH":"","EXCD":exchange,"SYMB":ticker,"GUBN":"0","BYMD":"20261231","MODP":"0"},credentials)
      if (d.get("output1") or {}).get("rsym")!="D"+exchange+ticker:raise ValueError("identity")
      rows=[r for r in d.get("output2",[]) if r.get("xymd") in ("20261231","20261230")]
      out.append({"symbol":symbol,"date":"20261231","prior":"20261230","rows":rows,"turnover_field":"tamt","source":"KIS dailyprice"})
    else:
      d=read("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice","FHKST03010100",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":ticker,"FID_INPUT_DATE_1":"20261229","FID_INPUT_DATE_2":"20261230","FID_PERIOD_DIV_CODE":"D","FID_ORG_ADJ_PRC":"1"},credentials)
      rows=[r for r in d.get("output2",[]) if r.get("stck_bsop_date") in ("20261230","20261229")]
      out.append({"symbol":symbol,"date":"20261230","prior":"20261229","rows":rows,"turnover_field":"acml_tr_pbmn","source":"KIS daily-itemchartprice"})
 except urllib.error.HTTPError as e:
    errs.append([symbol,e.code])
    if e.code in (401,403,429):break
 except Exception as e:errs.append([symbol,type(e).__name__])
 time.sleep(.15)
raw=json.dumps(out,ensure_ascii=False,separators=(",",":")).encode();enc=base64.b64encode(gzip.compress(raw,compresslevel=9)).decode()
print("ETF_TURN_SUMMARY="+json.dumps({"requested":len(ids),"calls":calls,"returned":len(out),"errors":errs,"sha256":hashlib.sha256(raw).hexdigest(),"chunks":(len(enc)+6999)//7000}),flush=True)
for i in range(0,len(enc),7000):print("ETF_TURN_DATA="+str(i//7000)+":"+enc[i:i+7000],flush=True)
