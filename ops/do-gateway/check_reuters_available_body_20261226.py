"""Inspect only legitimately returned article-detail fields; no paywall bypass, AI, or writes."""
import json,sys,urllib.parse,urllib.request,collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
from backend.us_reuters_own_news import text_of
items=[("ko-coinbase","tag:reuters.com,2026:newsml_L4N480083:0"),("ko-amazon","tag:reuters.com,2026:newsml_L4N480074:0"),("en-coinbase","tag:reuters.com,2026:newsml_L1N480043:0"),("en-amazon","tag:reuters.com,2026:newsml_L4N480071:0")]
def lengths(v,path,out):
    if isinstance(v,str):
        out[path]=len(v)
    elif isinstance(v,dict):
        for k,x in v.items():lengths(x,path+"."+str(k),out)
    elif isinstance(v,list):
        for x in v:lengths(x,path+"[]",out)
for label,ident in items:
    req=urllib.request.Request("https://api.tradingviewapi.com/api/news/"+urllib.parse.quote(ident,safe=""),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
    try:
      with urllib.request.urlopen(req,timeout=20) as response:raw=json.load(response)
      d=raw.get("data") or {}
      fields={}
      for key,value in d.items():
        if isinstance(value,str):fields[key]={"type":"str","chars":len(value)}
        elif isinstance(value,(list,dict)):
          marks={};lengths(value,key,marks)
          fields[key]={"type":type(value).__name__,"serialized_chars":len(json.dumps(value,ensure_ascii=False)),"extracted_chars":len(text_of(value)),"text_paths":{k:v for k,v in marks.items() if any(x in k.lower() for x in ("text","content","description","body","summary","paragraph"))}}
        else:fields[key]={"type":type(value).__name__}
      print("DETAIL="+json.dumps({"label":label,"title":d.get("title"),"id_match":d.get("id")==ident,"permission":d.get("permission"),"paywall":d.get("paywall"),"fields":fields,"body_chars":len(text_of(d.get("astDescription"))),"response_keys":list(raw.keys())},ensure_ascii=False),flush=True)
    except Exception as e:print("ERROR="+json.dumps({"label":label,"type":type(e).__name__}),flush=True)
