"""Read-only metadata for current source-verified market article; no article content or secrets printed."""
import sys,json,sqlite3
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_reuters_weekend as r
with sqlite3.connect("file:"+str(r.DB)+"?mode=ro",uri=True,timeout=3) as db:
    db.execute("PRAGMA query_only=ON")
    for ident,status,raw,result in db.execute("SELECT id,status,input,result FROM news WHERE id IN (?,?)",("tag:reuters.com,2027:newsml_L4N488036:0","tag:reuters.com,2027:newsml_L4N48803Y:0")):
        obj=json.loads(result or "{}");inp=json.loads(raw or "{}");lines=obj.get("lines") or []
        print("EDITOR_RESULT="+json.dumps({"id":ident,"status":status,"source_len":len(inp.get("body","")),"source_class":r.classify_reuters(inp),"publish":obj.get("publish"),"title_len":len(str(obj.get("title") or "")),"keyword_len":len(str(obj.get("keyword") or "")),"line_count":len(lines),"line_lengths":[len(x) if isinstance(x,str) else -1 for x in lines],"fields":list(obj.keys()),"retry_mark":inp.get("_market_editorial_v2")},ensure_ascii=False),flush=True)
