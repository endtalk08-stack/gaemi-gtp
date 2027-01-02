"""Check public breaking-list page availability, no access-control bypass."""
import urllib.request,urllib.error,json,re
url="https://kr.beincrypto.com/label/breaking/"
try:
 req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"text/html"})
 with urllib.request.urlopen(req,timeout=15) as res:
  html=res.read(2000000).decode("utf-8","replace")
  print("BEIN_BREAKINGPAGE="+json.dumps({"http":res.status,"content_type":res.headers.get("Content-Type"),"has_iran":("이란 공습" in html),"has_binance":("아이폰 보안" in html),"bytes":len(html),"headline_links":len(re.findall(r'href="https://kr\.beincrypto\.com/[^"]+/"',html))},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:print("BEIN_BREAKINGPAGE="+json.dumps({"http":e.code}),flush=True)
except Exception as e:print("BEIN_BREAKINGPAGE="+json.dumps({"error":type(e).__name__}),flush=True)
