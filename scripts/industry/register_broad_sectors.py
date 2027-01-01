"""Register 11 broad sectors from the cited Solactive §7.3 industry mapping.
Do not force an unmapped industry into a sector. No price or publication changes.
"""
import argparse
import json
import sqlite3
import shutil
from pathlib import Path

SOURCE="https://solactive.com/downloads/Guideline-Solactive-SOILGTE.pdf#page=23"
VERSION="Solactive ILIM Global Thematic Equity Index, v2.0, 2025-11-06, §7.3"
SECTORS={
    "Information Technology":("information_technology","정보기술"),
    "Communication Services":("communication_services","커뮤니케이션"),
    "Consumer Discretionary":("consumer_discretionary","경기소비재"),
    "Consumer Staples":("consumer_staples","필수소비재"),
    "Health Care":("health_care","헬스케어"),
    "Financials":("financials","금융"),
    "Industrials":("industrials","산업재"),
    "Energy":("energy","에너지"),
    "Materials":("materials","기초소재"),
    "Utilities":("utilities","유틸리티"),
    "Real Estate":("real_estate","부동산"),
}

def register(base, exact_registry, reference, out_db, out_json):
    data=json.loads(Path(exact_registry).read_text(encoding="utf-8"))
    mapping=json.loads(Path(reference).read_text(encoding="utf-8"))
    if set(mapping.values())!=set(SECTORS):raise ValueError("reference sector mismatch")
    normalized={}
    for k,v in mapping.items():
        key="".join(k.split())
        if key in normalized and normalized[key]!=v:raise ValueError("ambiguous mapping")
        normalized[key]=v
    broad={sid:{"label":label,"source_sector":name} for name,(sid,label) in SECTORS.items()}
    assignments={}
    unmatched=[]
    for iid,ind in data["industries"].items():
        raw=ind["source_industry"]
        found=mapping.get(raw)
        method="exact"
        if found is None:
            found=normalized.get("".join(raw.split()))
            method="whitespace_only"
        if found is None:
            unmatched.append({"industry_id":iid,"source_industry":raw,"reason":"not_in_reference"})
            continue
        assignments[iid]={"sector_id":SECTORS[found][0],"match_method":method}
    if len(assignments)!=129 or [x["source_industry"] for x in unmatched]!=["General Government"]:raise ValueError("unexpected unmatched")
    target=Path(out_db)
    if target.exists():raise FileExistsError(target)
    shutil.copy2(base,target)
    conn=sqlite3.connect(target)
    conn.execute("PRAGMA foreign_keys=ON")
    with conn:
        conn.executescript("""
        CREATE TABLE broad_sectors (
          sector_id TEXT PRIMARY KEY, label TEXT NOT NULL, source_sector TEXT UNIQUE NOT NULL,
          evidence_url TEXT NOT NULL,evidence_version TEXT NOT NULL);
        CREATE TABLE industry_broad_sector (
          industry_id TEXT PRIMARY KEY REFERENCES industries(industry_id),
          sector_id TEXT NOT NULL REFERENCES broad_sectors(sector_id),
          match_method TEXT NOT NULL CHECK(match_method IN ('exact','whitespace_only')));
        CREATE TABLE industry_broad_review (
          industry_id TEXT PRIMARY KEY REFERENCES industries(industry_id),reason TEXT NOT NULL);
        CREATE TABLE registry_supplement (
          symbol TEXT PRIMARY KEY REFERENCES instruments(symbol), observed_at TEXT NOT NULL,source TEXT NOT NULL);
        CREATE VIEW instrument_broad_industry AS
          SELECT i.symbol,i.market,i.exchange,i.ticker,i.name,i.instrument_type,m.industry_id,
             b.sector_id,s.label AS sector_label
          FROM instruments i LEFT JOIN industrial_membership m ON i.symbol=m.symbol
          LEFT JOIN industry_broad_sector b ON b.industry_id=m.industry_id
          LEFT JOIN broad_sectors s ON s.sector_id=b.sector_id;
        """)
        for sid,r in broad.items():conn.execute("INSERT INTO broad_sectors VALUES(?,?,?,?,?)",(sid,r["label"],r["source_sector"],SOURCE,VERSION))
        for iid,r in assignments.items():conn.execute("INSERT INTO industry_broad_sector VALUES(?,?,?)",(iid,r["sector_id"],r["match_method"]))
        for r in unmatched:conn.execute("INSERT INTO industry_broad_review VALUES(?,?)",(r["industry_id"],r["reason"]))
        supp=data["supplement"]
        for symbol in supp["symbols"]:
            r=data["instruments"][symbol]; iid=r["industry_id"]; ind=data["industries"].get(iid,{})
            conn.execute("INSERT INTO instruments VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (symbol,r["market"],r["exchange"],r["ticker"],r["name"],r["instrument_type"],json.dumps(r["share_classes"]),ind.get("source_parent"),ind.get("source_industry"),ind.get("source_parent_ko"),ind.get("source_label_ko"),supp["retrieved_at"]))
            conn.execute("INSERT INTO registry_supplement VALUES(?,?,?)",(symbol,supp["retrieved_at"],supp["source"]))
            if iid:conn.execute("INSERT INTO industrial_membership VALUES(?,?,?,?,?)",(symbol,iid,data["snapshot"]["snapshot_id"],supp["retrieved_at"],supp["source"]))
        assert conn.execute("SELECT COUNT(*) FROM instruments").fetchone()[0]==11057
        assert conn.execute("SELECT COUNT(*) FROM industrial_membership").fetchone()[0]==10475
        assert conn.execute("SELECT COUNT(*) FROM instrument_broad_industry WHERE sector_id IS NOT NULL").fetchone()[0]==10474
        assert conn.execute("SELECT COUNT(*) FROM broad_sectors").fetchone()[0]==11
        assert conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        rows=conn.execute("SELECT sector_label,market,COUNT(*) FROM instrument_broad_industry WHERE sector_id IS NOT NULL GROUP BY sector_label,market ORDER BY sector_label,market").fetchall()
    conn.close()
    data["broad_sectors"]=broad
    data["industry_broad_map"]=assignments
    data["broad_reference"]={"source":SOURCE,"version":VERSION,"unmatched":unmatched}
    Path(out_json).write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps(rows,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("base","exact_registry","reference","out_db","out_json"):p.add_argument(key)
    a=p.parse_args();register(a.base,a.exact_registry,a.reference,a.out_db,a.out_json)
