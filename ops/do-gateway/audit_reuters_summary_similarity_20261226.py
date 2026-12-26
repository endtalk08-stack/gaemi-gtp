"""Read-only metrics comparing actual source body and published Korean summary.
No article content or API credentials printed. No AI calls, DB or R2 writes.
"""
import sys, json, time, sqlite3, re, unicodedata, difflib, urllib.parse
from statistics import mean
sys.path.insert(0,"/opt/gaemigtp-news/app");sys.dont_write_bytecode=True
from backend import us_reuters_weekend as r
from backend import us_alpaca_private as p
def normal(s):return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",s).casefold())
def readable(s):return re.sub(r"\s+"," ",s).strip()
def sentences(s):
    return [readable(x) for x in re.split(r"\n+|(?<=[.!?。])\s+",s) if len(normal(x))>=8]
def copied_coverage(src,summary,k=18):
    # Character positions encompassed by an exact contiguous k-character match,
    # ignoring spaces/punctuation; not an infringement or semantic judgment.
    a,b=normal(src),normal(summary)
    if not b:return 0.0
    grams={a[i:i+k] for i in range(max(0,len(a)-k+1))}
    covered=bytearray(len(b))
    for i in range(max(0,len(b)-k+1)):
        if b[i:i+k] in grams:covered[i:i+k]=b"\x01"*k
    return round(100*sum(covered)/len(b),1)
def nums(s):
    return set(re.findall(r"(?<!\d)[+-]?\d+(?:\.\d+)?%?",s.replace(",","")))
with sqlite3.connect(r.DB.resolve().as_uri()+"?mode=ro",uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    now=time.time()
    published=r.feed(db,now)["items"]
    records={p.digest("reuters:"+ident)[:16]:(ident,raw) for ident,raw in db.execute("SELECT id,input FROM news WHERE status='private_ready'")}
    metrics=[]
    for item in published:
        ident,encoded=records[item["id"]];inp=json.loads(encoded)
        body=inp.get("body")
        if not body:
            detail=r.tv("/"+urllib.parse.quote(ident,safe=""))
            if detail.get("id")!=ident:raise ValueError("source_id_mismatch")
            body=r.clean_body(detail.get("astDescription"))
        if not body:
            print("AUDIT_MISSING="+json.dumps({"title":item["title"]},ensure_ascii=False),flush=True);continue
        summary=item["body"]
        a,b=normal(body),normal(summary)
        raw_sent=sentences(body);sum_sent=sentences(summary)
        similarities=[]
        for sentence in sum_sent:
            nb=normal(sentence)
            similarities.append(max((difflib.SequenceMatcher(None,normal(x),nb,autojunk=False).ratio() for x in raw_sent),default=0))
        size_src,size_out=len(readable(body)),len(readable(summary))
        row={"title":item["title"],"published":item["source_published_at"],"category":item["category"],
            "source_chars":size_src,"summary_chars":size_out,"remaining_pct":round(100*size_out/size_src,1),
            "reduced_pct":round(100*(1-size_out/size_src),1),"source_sentences":len(raw_sent),"summary_sentences":len(sum_sent),
            "exact_sentence_count":sum(x==1 for x in similarities),"near_sentence_count_85":sum(x>=.85 for x in similarities),
            "max_sentence_similarity_pct":round(max(similarities,default=0)*100,1),
            "mean_best_sentence_similarity_pct":round(mean(similarities)*100,1) if similarities else 0,
            "longest_exact_character_span_no_spaces":difflib.SequenceMatcher(None,a,b,autojunk=False).find_longest_match().size,
            "summary_covered_by_exact_18char_spans_pct":copied_coverage(body,summary,18),
            "summary_covered_by_exact_30char_spans_pct":copied_coverage(body,summary,30),
            "numeric_tokens_summary_not_verbatim_source":sorted(nums(summary)-nums(body)),
            "numeric_tokens_summary":len(nums(summary))}
        metrics.append(row)
        print("AUDIT="+json.dumps(row,ensure_ascii=False),flush=True)
    if metrics:
        s=sum(x["source_chars"] for x in metrics);o=sum(x["summary_chars"] for x in metrics)
        print("AUDIT_TOTAL="+json.dumps({"articles":len(metrics),"source_chars":s,"summary_chars":o,"remaining_pct":round(100*o/s,1),"reduced_pct":round(100*(1-o/s),1),"exact_sentences":sum(x["exact_sentence_count"] for x in metrics),"summary_sentences":sum(x["summary_sentences"] for x in metrics),"near_sentences":sum(x["near_sentence_count_85"] for x in metrics),"max_exact_span":max(x["longest_exact_character_span_no_spaces"] for x in metrics)},ensure_ascii=False),flush=True)
