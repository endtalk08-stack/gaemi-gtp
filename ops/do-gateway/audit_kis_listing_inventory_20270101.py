"""One-time public KIS master-file inventory, no credentials, live quote calls or writes."""
import collections, io, json, re, urllib.request, zipfile

BASE="https://new.real.download.dws.co.kr/common/master/"
def rows(filename):
    with urllib.request.urlopen(BASE+filename+".zip",timeout=20) as r:
        raw=r.read(20000001)
    if len(raw)>20000000: raise ValueError("download_too_large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=[i for i in z.infolist() if not i.is_dir() and i.filename.replace("\\","/").split("/")[-1].casefold()==filename.casefold()]
        if not members: members=[i for i in z.infolist() if not i.is_dir() and i.filename.casefold().endswith((".cod",".mst"))]\n        if len(members)!=1 or members[0].file_size>30000000: raise ValueError("unexpected_archive:"+str([(i.filename,i.file_size) for i in z.infolist()])[:120])
        return z.read(members[0]).decode("cp949").splitlines()
def emit(key,obj):print(key+"="+json.dumps(obj,ensure_ascii=False),flush=True)
for m in ("nas","nys","ams"):
    try:
        items=[];bad=0
        for line in rows(m+"mst.cod"):
            v=line.split("\t")
            if len(v)!=24:bad+=1;continue
            items.append({"symbol":v[4].strip(),"name":v[6].strip(),"english":v[7].strip(),"type":v[8].strip(),"industry":v[19].strip(),"etp":v[22].strip()})
        etfs=[x for x in items if x["type"]=="3" and x["etp"]=="001"]
        equities=[x for x in items if x["type"]=="2"]
        emit("MASTER_US",{"market":m,"rows":len(items),"bad":bad,"security_types":dict(collections.Counter(x["type"] for x in items)),"etp_types":dict(collections.Counter(x["etp"] for x in items if x["type"]=="3")),"etfs":len(etfs),"equity_count":len(equities),"industry_codes":dict(collections.Counter(x["industry"] for x in equities)),"copper_matches":[x for x in etfs if x["symbol"] in {"COPX","CPER","COPJ","COPP","ICOP","CPXR","CPMN"}],"present_etfs":[x["symbol"] for x in etfs]})
    except Exception as e:emit("MASTER_ERROR",{"market":m,"error":type(e).__name__,"detail":str(e)[:150]})
for m,n in (("kospi",227),("kosdaq",221)):
    try:
        items=[];bad=0
        for line in rows(m+"_code.mst"):
            if len(line)<n+21:bad+=1;continue
            # Official KIS sample lengths include the line ending.
            head,tail=line[:-n],line[-n:]
            items.append({"symbol":head[:9].strip(),"isin":head[9:21].strip(),"name":head[21:].strip(),"type":tail[:2].strip(),"industry":[tail[3:7],tail[7:11],tail[11:15]]})
        etfs=[x for x in items if x["type"] in {"EF","FE"}]
        emit("MASTER_KR",{"market":m,"rows":len(items),"bad":bad,"types":dict(collections.Counter(x["type"] for x in items)),"etfs":len(etfs),"copper_matches":[x for x in etfs if "구리" in x["name"]],"present_etfs":[x["symbol"] for x in etfs]})
    except Exception as e:emit("MASTER_ERROR",{"market":m,"error":type(e).__name__,"detail":str(e)[:150]})
