"""Export the validated industry review DB into one versioned private registry.
Never publish or upload automatically. Keep legacy taxonomy and article data intact.
"""
import argparse
import json
import sqlite3
from pathlib import Path

def export(db, exact=None):
    with sqlite3.connect(f"file:{Path(db).resolve()}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or conn.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("invalid review database")
        snapshots = [dict(x) for x in conn.execute("SELECT * FROM registry_snapshot")]
        if len(snapshots) != 1:
            raise ValueError("expected one verified snapshot")
        industries = {r["industry_id"]: {k:r[k] for k in ("source_industry","source_label_ko","source_parent","source_parent_ko")} for r in conn.execute("SELECT * FROM industries ORDER BY industry_id")}
        instruments = {}
        for row in conn.execute("""SELECT i.symbol,i.market,i.exchange,i.ticker,i.name,i.instrument_type,i.share_classes,m.industry_id
                                   FROM instruments i LEFT JOIN industrial_membership m USING(symbol) ORDER BY i.symbol"""):
            record = dict(row); symbol=record.pop("symbol"); record["share_classes"]=json.loads(record["share_classes"])
            if record["industry_id"] and record["industry_id"] not in industries:
                raise ValueError("unknown industrial membership")
            instruments[symbol]=record
        snap=snapshots[0]
        for market,field in [("US","america_total"),("KR","korea_total")]:
            if sum(r["market"]==market for r in instruments.values())!=snap[field]:
                raise ValueError("incomplete snapshot")
        result={"schema_version":1,"snapshot":snap,"industries":industries,"instruments":instruments}
        if exact is not None:
            supplement=json.loads(Path(exact).read_text(encoding="utf-8"))
            if supplement.get("success") is not True: raise ValueError("exact-symbol query failed")
            by_source={v["source_industry"]:k for k,v in industries.items()}
            added=[]
            for row in supplement["data"]["data"]:
                symbol=row["symbol"]; v=row["values"]
                if symbol in instruments: continue
                exchange,ticker=symbol.split(":",1)
                if (exchange not in ("NASDAQ","NYSE","AMEX") or v["name"]!=ticker or
                    v["type"] not in ("stock","dr") or v["industry"] not in by_source): raise ValueError("unverified supplement")
                instruments[symbol]={"market":"US","exchange":exchange,"ticker":ticker,"name":v["description"],
                    "instrument_type":v["type"],"share_classes":v["typespecs"],"industry_id":by_source[v["industry"]] if v["type"]=="stock" else None}
                added.append(symbol)
            result["supplement"]={"source":"exact-symbol query", "retrieved_at":"2027-01-02T01:10:58+09:00",
                "symbols":sorted(added),"missing":supplement["data"].get("missing",[])}
        return result
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("db");parser.add_argument("output");parser.add_argument("--exact");args=parser.parse_args()
    output=Path(args.output); data=export(args.db,args.exact)
    tmp=output.with_suffix(output.suffix+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    tmp.replace(output)
    print(len(data["industries"]),len(data["instruments"]),sum(v["industry_id"] is not None for v in data["instruments"].values()))
