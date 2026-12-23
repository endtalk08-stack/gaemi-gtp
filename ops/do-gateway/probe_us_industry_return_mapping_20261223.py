"""Read only: cached US industry rate and official labels from existing local quote service."""
import http.client,json,ssl
ctx=ssl._create_unverified_context()
c=http.client.HTTPSConnection("127.0.0.1",443,context=ctx,timeout=20)
try:
    c.request("GET","/market/us-industries?view=heatmap",headers={"Host":"quotes.gaemigtp.com"})
    r=c.getresponse();data=json.loads(r.read())
    print("RATE_HTTP="+json.dumps({"status":r.status,"ok":data.get("ok"),"fetched_at":data.get("fetched_at"),"stale":data.get("stale"),"source":data.get("source")}))
    for row in data.get("items",[]):
        fields=("key","name","code","codes","official_name","official_english_name","change_pct","perf_5d","perf_1m","change_method","mapping_status")
        print("RATE_GROUP="+json.dumps({k:row.get(k) for k in fields},ensure_ascii=False))
    print("RATE_UNMATCHED="+json.dumps(data.get("unmatched_official_industries"),ensure_ascii=False))
finally:c.close()
