# 02 연준 공식뉴스 AI — 독립 실행 및 일정 연동 (2026-12-10)

## 공통 원칙
- 모델: Groq `openai/gpt-oss-20b`. 모델/API 키만 공통 사용하며 프롬프트·검증·실행 상태는 독립.
- 시장분석 AI, RSS 자체뉴스 AI의 프롬프트와 검증 코드를 가져오지 않는다.
- 연준 공식 일정·RSS 수집 로직은 변경하지 않는다. 기존 일정 실행기에서 저장된 일정만 읽는다.
- AI 실패가 기존 경제일정 수집이나 발표 뉴스 생성을 중단시키지 않도록 별도 예외 처리한다.
- 실제 운영 연결은 기존 DigitalOcean 통합 게이트웨이 및 기존 배포 절차만 사용한다.

## 입력과 대상
- 공식 일정: `backend/us_econ_calendar.py`가 이미 수집하는 연준 `Speeches`, `Testimony`, `FOMC Meetings` 항목.
- 공식 RSS: Federal Reserve `speeches.xml`, `testimony.xml`.
- FOMC 기자회견: 일정 날짜로 공식 미디어센터의 `FOMCpresconfYYYYMMDD.pdf` 개회사 원문을 확인한다. PDF 텍스트 추출은 `pypdf` 사용.
- 금리결정 자체뉴스는 기존 경제일정의 OWNNEWS 경로를 유지해 중복 생성하지 않는다.

## 실행과 결과
- 기존 `gaemigtp-us-econ-calendar.timer`의 1분 주기를 재사용한다. 새 timer/service는 만들지 않는다.
- 일정 시각이 지난 이벤트만 처리한다. RSS는 5분 간격으로 확인하고, 일정 이후 48시간까지만 대기한다.
- 일정의 발언자·종류·시간과 RSS 제목/날짜를 맞춘 뒤 공식 HTML/PDF 원문을 가져온다. 원문이 아직 없으면 AI 호출 없이 대기한다.
- 한 번의 일정 실행에서 유료 AI 요청은 최대 1건. AI 실패 시 20분 간격, 최대 3회 재시도. 성공한 URL/일정은 별도 상태 파일로 중복 방지.
- 전용 프롬프트 출력: 제목 없이 원문 내용을 자연스럽게 설명하는 한국어 서술형 2문장 요약과 별도 키워드 1개. 키워드 나열이나 제목식 한 줄 요약은 금지한다. 시장 방향·투자 의견·원문 밖 해석은 생성하지 않는다.
- 기존 `add_news()`를 통해 `news/stocks/us/OWNNEWS.json`에 병합한다. 기존 경제지표·실적 항목을 덮어쓰지 않는다.
- 기사 게시 시 `published_at`은 공식 원문 발행 시각, `ai_analyzed_at`은 실제 AI 생성 시각으로 분리한다.
- FOMC PDF는 현재 공식 문서에 공개된 기자회견 개회사 transcript 범위만 처리하며, 질의응답 전체 transcript가 있다고 가정하지 않는다.

## 변경 파일
- `backend/us_fed_own_news.py`: 독립 20B 프롬프트(제목 없는 2문장 요약), 공식 RSS/HTML/PDF 처리, 일정 매칭, 재시도·중복 방지.
- `backend/us_econ_calendar.py`: 기존 일정 timer에서 환경변수 opt-in일 때만 새 엔진 호출. 일정 수집 로직은 변경하지 않음.
- `ops/systemd/gaemigtp-us-econ-calendar.service`: 기존 `news-worker.env`를 선택적으로 읽고 `GAEMI_FED_OWN_NEWS_ENABLED=1` 설정. 기존 timer 재사용.
- `requirements.txt`: 공식 기자회견 PDF 텍스트 추출용 `pypdf` 선언.
- `tests/test_us_fed_own_news.py`: RSS·발언자/일정 매칭·HTML/PDF·중복·제목 없는 2문장 요약·20B 요청 형태 테스트.
- `functions/news/macro/us.js` 및 `frontend/widgets/news/news-widget.js`: 연준 자체뉴스만 본문형으로 표시하고, 별도 제목 없이 두 문장을 목록·상세·방송에서 사용.
- `ops/do-gateway/test_fed_20b_non_speech_20261210.py`: 실제 운영 `GROQ_API_KEY`를 사용하는 증언·FOMC 기자회견 원문 2건의 읽기 전용 20B 호출. R2/DB/OWNNEWS/사이트 게시 없음.
- `.github/do-gateway/request.json`: 승인 후 main 병합 시 기존 DigitalOcean 게이트웨이로 위 단발 테스트만 실행하도록 요청.

## 영향 없음
- `backend/us_market_ai.py` 및 시장분석 프롬프트/검증.
- `backend/us_macro_news.py`의 기존 RSS 수집·번역.
- 기존 TradingView 경제일정 수집, 일정 UI, 경제지표/실적 자체뉴스.
- R2 바인딩, Cloudflare Pages API, DB, 별도 서버 배포 경로.

## 진행 상태
- [x] 기존 연준 공식 일정에 연설·증언·기자회견 분류가 존재함을 확인.
- [x] 공식 Fed RSS의 전체 연설·증언 피드 확인.
- [x] 연설·증언·FOMC 기자회견 개회사 원문을 처리하도록 엔진 확장.
- [x] 기존 1분 일정 timer에 opt-in 연결. 별도 timer/service 추가 없음.
- [x] 기존 OWNNEWS 목록에 병합하는 방식으로 연결. 새 전용 뉴스 저장소를 만들지 않음.
- [x] 단위 테스트 작성 및 Pages CI에 실행 단계 추가.
- [x] 증언 원문(2026-12-01 Bowman) 및 FOMC 기자회견 개회사 PDF(2026-12-09) 확인.
- [x] 기존 DO 게이트웨이에서 증언 원문 11,173자를 확보해 실제 20B 호출을 시도함.
- [x] 첫 실제 호출에서 Groq 400 오류 확인: strict JSON schema 응답에 `keyword`가 누락되어 호출이 거부됨.
- [x] 해결: strict schema 강제를 JSON object 모드로 바꾸고, 모델이 키워드를 생략한 경우 제목의 핵심 주제를 키워드로 사용하도록 완화. 시장분석 프롬프트에는 영향 없음.
- [x] 누락 키워드 대체 동작 단위 테스트 추가.
- [x] 기존 DO 게이트웨이의 읽기 전용 테스트 재실행 요청을 새 request ID로 준비.
- [ ] PR Actions·미리보기 검증.
- [ ] 사용자 승인 후 main 병합 및 실제 20B 2건 재실행.
- [x] JSON object 모드에서 실제 20B가 보먼 증언·FOMC 기자회견의 2문장 요약과 키워드를 생성함을 확인(이전 제목 포함 형식).
- [x] 후처리에서 `W.` 영문 이니셜을 문장 종결부호로 오인하는 문제를 수정하고 회귀 테스트 통과.
- [x] 현재 출력 요구사항 변경: 생성 제목 제거, 원문 전체를 설명하는 서술형 2문장 요약, 키워드 별도 추출.
- [x] OWNNEWS에는 `title` 빈 값과 `summary` 2문장을 저장하고, Pages API·뉴스위젯은 연준 항목만 본문형으로 표시하도록 분리.
- [ ] 제목 없는 새 형식의 Fed 단위 테스트·Pages 미리보기 검증.
- [ ] 제목 없는 새 형식으로 증언·기자회견 실제 20B 재호출.
- [ ] 실제 20B 출력의 사실성·2문장 요약 품질 검토.
- [ ] 테스트 통과 후 별도 운영 반영 승인 및 기존 통합 배포 경로 적용.
- [ ] OWNNEWS 병합·AI 분석시간 표시·운영 사이트 반영 검증.

## 이전 실제 호출 기록
- 2026-12-10 공식 FOMC 성명 861자에 GPT-OSS 20B 실제 호출 성공(총 659토큰).
- 2026-12-10 보먼 증언 재시험: 실제 GPT-OSS 20B 응답에서 제목·2개 문장·키워드 생성 성공. 후처리 문장 분리기가 `Michelle W. Bowman`의 `W.`를 문장 경계로 잘못 판단했으나 이후 영문 이니셜 보호 정규식 수정 및 회귀 테스트 완료.
- 2026-12-10 보먼 증언·FOMC 기자회견 개회사 실제 20B 호출 2건 성공(총 5,469토큰). 이 테스트는 제목을 포함하던 이전 출력 형식으로 수행했으므로 제목 없는 새 형식의 실호출 검증은 별도로 필요.
- 위 호출은 금리결정 성명 테스트이며, 증언·기자회견 개회사 테스트를 통과한 것으로 간주하지 않는다.
- 이번 단발 테스트는 증언과 기자회견 PDF 각각 실제 원문을 넣어 20B 호출만 확인한다. 뉴스 게시·R2/DB 쓰기는 하지 않는다.
