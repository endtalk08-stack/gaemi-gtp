"""Review-only exact label/alias search across the full KIS ETF catalog. No automatic assignments or quotes."""
import io,json,re,unicodedata,urllib.request,zipfile
from pathlib import Path

BASE="https://new.real.download.dws.co.kr/common/master/"
TAXONOMY=Path("/opt/gaemigtp-news/app/backend/data/sector_theme.json")
def rows(filename):
    with urllib.request.urlopen(BASE+filename+".zip",timeout=20) as r:raw=r.read(20000001)
    if len(raw)>20000000:raise ValueError("archive_too_large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=[i for i in z.infolist() if not i.is_dir() and i.filename.casefold().endswith((".cod",".mst"))]
        if len(members)!=1 or members[0].file_size>30000000:raise ValueError("archive_identity")
        return z.read(members[0]).decode("cp949").splitlines()
def norm(text):return re.sub(r"[^a-z0-9가-힣]+"," ",unicodedata.normalize("NFKC",str(text)).lower()).strip()
catalog={"us":[],"kr":[]}
for m in ("nas","nys","ams"):
    for line in rows(m+"mst.cod"):
        v=line.split("\t")
        if len(v)!=24:raise ValueError("unexpected_US_master_width")
        if v[8].strip()=="3" and v[22].strip()=="001":
            catalog["us"].append((v[4].strip(),m.upper(),norm(v[6]+" "+v[7])))
for m,n in (("kospi",227),("kosdaq",221)):
    for line in rows(m+"_code.mst"):
        if len(line)<n+21:raise ValueError("unexpected_KR_master_width")
        head,tail=line[:-n],line[-n:]
        if tail[:2].strip() in {"EF","FE"}:
            catalog["kr"].append((head[:9].strip(),m.upper(),norm(head[21:].strip())))
tax=json.loads(TAXONOMY.read_text())
nodes=[*tax["sectors"],*[r for r in tax["themes"] if r["kind"]=="industry_theme"]]
print("CANDIDATE_CATALOG_COUNTS="+json.dumps({k:len(v) for k,v in catalog.items()}),flush=True)
for n in nodes:
    # Existing labels and aliases ONLY. All are candidates, not ETF mandate classifications.
    terms=set(norm(x) for x in [n["label"],*n.get("aliases",[])])
    terms={t for t in terms if len(t.replace(" ",""))>=2 and (re.search("[가-힣]",t) or len(t)>=4)}
    patterns=[re.compile(r"(?<![a-z0-9])"+re.escape(t)+r"(?![a-z0-9])") if not re.search("[가-힣]",t) else re.compile(re.escape(t)) for t in terms]
    out={}
    for market,items in catalog.items():
        matches=[{"ticker":s,"exchange":ex} for s,ex,label in items if any(p.search(label) for p in patterns)]
        out[market]={"candidate_count":len(matches),"sample":matches[:8]}
    print("INDUSTRY_NAME_CANDIDATES="+json.dumps({"id":n["id"],"name":n["label"],**out},ensure_ascii=False),flush=True)
