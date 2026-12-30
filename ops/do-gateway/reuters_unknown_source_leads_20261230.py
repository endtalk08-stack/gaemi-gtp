"""Read-only, inspect the first source paragraph for ambiguous Reuters classifications."""
import sqlite3,json
from pathlib import Path
db=sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
titles=json.loads("[\"반도체주, AI 관련주, 아바쿠스 글로벌\",\"AI 관련주, 크루즈 운영사 관련주, XPLR 인프라스트럭처\",\"미국의 쿠바 공습 후 세계 증시 압박, 달러 상승\",\"호주의 NEXTDC, 경영권 프리미엄 부재 이유로 굿맨-디지털 리얼티 제안 거부\",\"호주의 NEXTDC, 굿맨-디지털 리얼티 제안 거부… 경영권 원하면 그에 상응하는 대가 지불해야\",\"2027년 앞두고 美 증시 강세장에 드리우는 먹구름\",\"2027년 글로벌 머니마켓 좌우할 세 가지 요인\",\"연준, 독립 전쟁에서 승리했지만 비난은 계속 이어진다: 마이크 돌란\",\"이탈리아 - 12월 29일 주목할 요인\",\"미군의 공습 이후 항공사들, 쿠바행 항공편 운항 중단\",\"AI 거래와 쿠바 불안감 지속에 미국 주식 선물 하락, 수익률 급등\",\"캐나다 뉴 스트라투스 에너지, 베네수엘라 석유 계약 2건에서 지분 과반 확보\",\"아이온큐\",\"아이온큐, 제미나이 스페이스 스테이션\",\"구글, 테스트 환경 침해로 공격자가 제미나이 AI 모델 2종의 코드를 탈취했다고 밝혀\"]")
rows=[]
for title,raw in db.execute("SELECT title,input FROM news WHERE status='private_ready'"):
 if title in titles:
  inp=json.loads(raw or "{}")
  rows.append({"title":title,"lead":(inp.get("body") or "")[:450]})
print("RESULT="+json.dumps(rows,ensure_ascii=False),flush=True)
