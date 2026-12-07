"""Read-only model discovery, no generation or credential logging."""
import os,json,urllib.request,urllib.error
key=os.environ.get("GROQ_API_KEY")
if not key: raise SystemExit("groq_key_missing")
req=urllib.request.Request("https://api.groq.com/openai/v1/models",headers={"Authorization":"Bearer "+key})
try:
    with urllib.request.urlopen(req,timeout=15) as res: data=json.load(res)
    ids={x.get("id") for x in data.get("data",[])}
    print("GROQ_MODEL_ACCESS="+json.dumps({"qwen_listed":"qwen/qwen3.8-27b" in ids,"qwen_models":sorted(x for x in ids if isinstance(x,str) and x.startswith("qwen/")),"gpt20_listed":"openai/gpt-oss-20b" in ids,"gpt120_listed":"openai/gpt-oss-120b" in ids}),flush=True)
except urllib.error.HTTPError as e:
    print("GROQ_MODELS_HTTP="+str(e.code),flush=True)
    try:
        err=json.loads(e.read()).get("error",{})
        print("GROQ_MODELS_ERROR="+json.dumps({k:str(err.get(k,""))[:120] for k in ("type","code")}),flush=True)
    except Exception: pass
    raise SystemExit(2)
