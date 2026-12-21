"""Read-only source check for the two articles selected by the private Samsung previews."""
import json
import sys
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.services.news_detail import read_selected_article_details
items = [
 {"title":"냉각팬 소리 줄일 칩을 찾아라…뉴로모픽 관련주 매수세의 출발점","url":"https://www.pinpointnews.co.kr/news/articleView.html?idxno=516296"},
 {"title":"삼전닉스부터 中 창신메모리까지…미래에셋, 순수 메모리 ETF 출시","url":"https://www.sedaily.com/article/20129236"}
]
norm=lambda s: "".join(str(s).split())
for i, row in enumerate(read_selected_article_details(items,limit=2,with_sources=True,skip_links=True) or []):
    excerpt=norm(row.get("text","") if isinstance(row,dict) else "")
    linked="차세대AI반도체기술개발기대가투자심리를뒷받침" in excerpt
    samsung="삼성전자는4.15%올라" in excerpt
    etf="삼성전자(23%)" in excerpt
    print("SOURCE_REASON_CHECK="+json.dumps({"index":i,"read":bool(excerpt),"explicit_investor_expectation":linked,"samsung_up_in_source":samsung,"etf_weight_in_source":etf}),flush=True)
