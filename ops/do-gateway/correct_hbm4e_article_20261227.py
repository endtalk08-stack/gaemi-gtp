"""Owner-requested single existing Reuters article metadata correction. No AI, trading or prompt changes."""
import sys, json, os, time, sqlite3, hashlib
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_reuters_weekend as job
from backend.us_macro_news import _load_wire_taxonomy, _wire_classification
url="https://kr.tradingview.com/news/reuters.com,2026:newsml_L4N481023:0/"
expected="26f2abc4d1a6b649"
title="SK하이닉스, HBM4E 칩 양산 개시"
def out(tag,obj): print(tag+"="+json.dumps(obj,ensure_ascii=False),flush=True)
db=sqlite3.connect(str(job.DB),timeout=5)
try:
    db.execute("BEGIN IMMEDIATE")
    match=db.execute("SELECT id,input,result,analyzed_at FROM news WHERE source_url=? AND status='private_ready'",(url,)).fetchall()
    if len(match)!=1: raise ValueError("single_existing_article_required")
    ident,inp_raw,result_raw,analyzed=match[0]
    assert hashlib.sha256(("reuters:"+ident).encode()).hexdigest()[:16]==expected
    inp=json.loads(inp_raw); result=json.loads(result_raw)
    assert result.get("title")==title and result.get("main_category")=="종목" and result.get("category")=="수급"
    assert result.get("keyword")=="HBM4E 양산" and "000660" in inp.get("tickers",[])
    assert "HBM4E" in inp.get("body","") and any(x in inp["body"].lower() for x in ("양산","mass production","high-volume production"))
    assert time.time()-86400<analyzed<=time.time()+300
    taxonomy=_load_wire_taxonomy()
    fields=_wire_classification({"related_sectors":["반도체"],"related_themes":["HBM"]},inp.get("headline",""),taxonomy)
    assert fields.get("related_sector_ids")==["semiconductor"] and fields.get("related_theme_ids")==["hbm"]
    assert result.get("related_sector_ids")==["semiconductor"] and not result.get("related_theme_ids")
    original=dict(result)
    result["category"]="제품"
    result["related_themes"]=fields["related_themes"]
    result["related_theme_ids"]=fields["related_theme_ids"]
    assert job.valid(result)
    assert {k for k in result if result.get(k)!=original.get(k)}=={"category","related_themes","related_theme_ids"}
    backup=job.DB.parent/"review-26f2abc4d1a6b649-before.json"
    fd=os.open(backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        json.dump({"id":ident,"result":original},f,ensure_ascii=False)
        f.flush();os.fsync(f.fileno())
    n=db.execute("UPDATE news SET result=? WHERE id=? AND result=? AND analyzed_at=? AND status='private_ready'",(json.dumps(result,ensure_ascii=False),ident,result_raw,analyzed)).rowcount
    assert n==1
    db.commit()
    out("CORRECTION",{"public_id":expected,"before":original["category"],"after":result["category"],"sector":result["related_sectors"],"theme":result["related_themes"],"changed_rows":n,"ai_calls":0,"time_unchanged":True,"backup_saved":True})
finally:
    db.close()
