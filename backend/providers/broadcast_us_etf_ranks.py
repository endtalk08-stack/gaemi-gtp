"""US broadcast ETF return ranks with a dated, cap-sorted holding shortlist.

Membership: published holdings tables linked below, sampled top 25 by weight,
then sorted by observed company market cap for US-traded equities. Not an
exhaustive constituent list; no recurring external holdings scraping.
"""
from datetime import datetime,timezone
import json
import time

from backend.providers.broadcast_etf_ranks import auth, cached, number, read
US_SOURCE="kis:regular-etf+registered-cap-holdings"
US_ETFS={"XLK":"정보기술","XLV":"헬스케어","XLF":"금융","XLY":"경기소비재","XLC":"커뮤니케이션",
         "XLI":"산업재","XLP":"필수소비재","XLE":"에너지","XLU":"유틸리티","XLRE":"부동산","XLB":"소재",
         "SOXX":"반도체","XBI":"바이오","IGV":"AI·소프트웨어","CIBR":"사이버보안","IYZ":"통신·네트워크",
         "FDN":"인터넷","UFO":"우주","XRT":"유통","DRIV":"자동차·모빌리티","AWAY":"여행","VOLT":"전력설비"}
# Each source is https://stockanalysis.com/etf/{symbol.lower()}/holdings/ .
# Registered 2026-12-25, cap ranking based on public equity market-cap data.
# No prices or change percentages are embedded in this static registry.
REGISTERED_ON="2026-12-25"
US_HOLDINGS=json.loads(r'''
{
 "XLK": [
  {
   "symbol": "AAPL",
   "name": "애플",
   "exchange": "NAS"
  },
  {
   "symbol": "MSFT",
   "name": "마이크로소프트",
   "exchange": "NAS"
  },
  {
   "symbol": "NVDA",
   "name": "엔비디아",
   "exchange": "NAS"
  },
  {
   "symbol": "AVGO",
   "name": "브로드컴",
   "exchange": "NAS"
  },
  {
   "symbol": "MU",
   "name": "마이크론",
   "exchange": "NAS"
  },
  {
   "symbol": "AMD",
   "name": "AMD",
   "exchange": "NAS"
  },
  {
   "symbol": "PLTR",
   "name": "팔란티어",
   "exchange": "NAS"
  },
  {
   "symbol": "CSCO",
   "name": "시스코",
   "exchange": "NAS"
  },
  {
   "symbol": "PANW",
   "name": "팔로알토 네트웍스",
   "exchange": "NAS"
  },
  {
   "symbol": "ORCL",
   "name": "오라클",
   "exchange": "NYS"
  }
 ],
 "XLV": [
  {
   "symbol": "LLY",
   "name": "일라이 릴리",
   "exchange": "NYS"
  },
  {
   "symbol": "JNJ",
   "name": "존슨앤드존슨",
   "exchange": "NYS"
  },
  {
   "symbol": "ABBV",
   "name": "애브비",
   "exchange": "NYS"
  },
  {
   "symbol": "MRK",
   "name": "머크",
   "exchange": "NYS"
  },
  {
   "symbol": "UNH",
   "name": "유나이티드헬스",
   "exchange": "NYS"
  },
  {
   "symbol": "TMO",
   "name": "써모피셔",
   "exchange": "NYS"
  },
  {
   "symbol": "AMGN",
   "name": "암젠",
   "exchange": "NAS"
  },
  {
   "symbol": "GILD",
   "name": "길리어드",
   "exchange": "NAS"
  },
  {
   "symbol": "ABT",
   "name": "애보트",
   "exchange": "NYS"
  },
  {
   "symbol": "DHR",
   "name": "다나허",
   "exchange": "NYS"
  }
 ],
 "XLF": [
  {
   "symbol": "V",
   "name": "비자",
   "exchange": "NYS"
  },
  {
   "symbol": "JPM",
   "name": "JP모건",
   "exchange": "NYS"
  },
  {
   "symbol": "BRK.B",
   "name": "버크셔 해서웨이",
   "exchange": "NYS"
  },
  {
   "symbol": "MA",
   "name": "마스터카드",
   "exchange": "NYS"
  },
  {
   "symbol": "BAC",
   "name": "뱅크오브아메리카",
   "exchange": "NYS"
  },
  {
   "symbol": "MS",
   "name": "모건스탠리",
   "exchange": "NYS"
  },
  {
   "symbol": "GS",
   "name": "골드만삭스",
   "exchange": "NYS"
  },
  {
   "symbol": "WFC",
   "name": "웰스파고",
   "exchange": "NYS"
  },
  {
   "symbol": "AXP",
   "name": "아메리칸익스프레스",
   "exchange": "NYS"
  },
  {
   "symbol": "C",
   "name": "씨티그룹",
   "exchange": "NYS"
  }
 ],
 "XLY": [
  {
   "symbol": "AMZN",
   "name": "아마존",
   "exchange": "NAS"
  },
  {
   "symbol": "TSLA",
   "name": "테슬라",
   "exchange": "NAS"
  },
  {
   "symbol": "HD",
   "name": "홈디포",
   "exchange": "NYS"
  },
  {
   "symbol": "MCD",
   "name": "맥도날드",
   "exchange": "NYS"
  },
  {
   "symbol": "TJX",
   "name": "TJX",
   "exchange": "NYS"
  },
  {
   "symbol": "LOW",
   "name": "로우스",
   "exchange": "NYS"
  },
  {
   "symbol": "SBUX",
   "name": "스타벅스",
   "exchange": "NAS"
  },
  {
   "symbol": "BKNG",
   "name": "부킹홀딩스",
   "exchange": "NAS"
  },
  {
   "symbol": "ABNB",
   "name": "에어비앤비",
   "exchange": "NAS"
  },
  {
   "symbol": "MAR",
   "name": "메리어트",
   "exchange": "NAS"
  }
 ],
 "XLC": [
  {
   "symbol": "GOOGL",
   "name": "알파벳",
   "exchange": "NAS"
  },
  {
   "symbol": "META",
   "name": "메타",
   "exchange": "NAS"
  },
  {
   "symbol": "NFLX",
   "name": "넷플릭스",
   "exchange": "NAS"
  },
  {
   "symbol": "DIS",
   "name": "디즈니",
   "exchange": "NYS"
  },
  {
   "symbol": "VZ",
   "name": "버라이즌",
   "exchange": "NYS"
  },
  {
   "symbol": "TMUS",
   "name": "T모바일",
   "exchange": "NAS"
  },
  {
   "symbol": "APP",
   "name": "앱러빈",
   "exchange": "NAS"
  },
  {
   "symbol": "T",
   "name": "AT&T",
   "exchange": "NYS"
  },
  {
   "symbol": "CMCSA",
   "name": "컴캐스트",
   "exchange": "NAS"
  },
  {
   "symbol": "LYV",
   "name": "라이브네이션",
   "exchange": "NYS"
  }
 ],
 "XLI": [
  {
   "symbol": "GE",
   "name": "GE 에어로스페이스",
   "exchange": "NYS"
  },
  {
   "symbol": "RTX",
   "name": "RTX",
   "exchange": "NYS"
  },
  {
   "symbol": "CAT",
   "name": "캐터필러",
   "exchange": "NYS"
  },
  {
   "symbol": "GEV",
   "name": "GE 버노바",
   "exchange": "NYS"
  },
  {
   "symbol": "DE",
   "name": "디어",
   "exchange": "NYS"
  },
  {
   "symbol": "UNP",
   "name": "유니언 퍼시픽",
   "exchange": "NYS"
  },
  {
   "symbol": "LMT",
   "name": "록히드 마틴",
   "exchange": "NYS"
  },
  {
   "symbol": "ETN",
   "name": "이튼",
   "exchange": "NYS"
  },
  {
   "symbol": "BA",
   "name": "보잉",
   "exchange": "NYS"
  },
  {
   "symbol": "UBER",
   "name": "우버",
   "exchange": "NYS"
  }
 ],
 "XLP": [
  {
   "symbol": "WMT",
   "name": "월마트",
   "exchange": "NAS"
  },
  {
   "symbol": "COST",
   "name": "코스트코",
   "exchange": "NAS"
  },
  {
   "symbol": "PG",
   "name": "P&G",
   "exchange": "NYS"
  },
  {
   "symbol": "KO",
   "name": "코카콜라",
   "exchange": "NYS"
  },
  {
   "symbol": "PM",
   "name": "필립모리스",
   "exchange": "NYS"
  },
  {
   "symbol": "PEP",
   "name": "펩시코",
   "exchange": "NAS"
  },
  {
   "symbol": "MO",
   "name": "알트리아",
   "exchange": "NYS"
  },
  {
   "symbol": "MNST",
   "name": "몬스터",
   "exchange": "NAS"
  },
  {
   "symbol": "MDLZ",
   "name": "몬델리즈",
   "exchange": "NAS"
  },
  {
   "symbol": "CL",
   "name": "콜게이트",
   "exchange": "NYS"
  }
 ],
 "XLE": [
  {
   "symbol": "XOM",
   "name": "엑손모빌",
   "exchange": "NYS"
  },
  {
   "symbol": "CVX",
   "name": "셰브론",
   "exchange": "NYS"
  },
  {
   "symbol": "COP",
   "name": "코노코필립스",
   "exchange": "NYS"
  },
  {
   "symbol": "VLO",
   "name": "발레로",
   "exchange": "NYS"
  },
  {
   "symbol": "MPC",
   "name": "마라톤석유",
   "exchange": "NYS"
  },
  {
   "symbol": "PSX",
   "name": "필립스66",
   "exchange": "NYS"
  },
  {
   "symbol": "WMB",
   "name": "윌리엄스",
   "exchange": "NYS"
  },
  {
   "symbol": "EOG",
   "name": "EOG리소스",
   "exchange": "NYS"
  },
  {
   "symbol": "KMI",
   "name": "킨더모건",
   "exchange": "NYS"
  },
  {
   "symbol": "SLB",
   "name": "슐럼버거",
   "exchange": "NYS"
  }
 ],
 "XLU": [
  {
   "symbol": "NEE",
   "name": "넥스트에라 에너지",
   "exchange": "NYS"
  },
  {
   "symbol": "SO",
   "name": "서던",
   "exchange": "NYS"
  },
  {
   "symbol": "DUK",
   "name": "듀크에너지",
   "exchange": "NYS"
  },
  {
   "symbol": "CEG",
   "name": "컨스텔레이션 에너지",
   "exchange": "NAS"
  },
  {
   "symbol": "AEP",
   "name": "아메리칸일렉트릭",
   "exchange": "NAS"
  },
  {
   "symbol": "D",
   "name": "도미니언",
   "exchange": "NYS"
  },
  {
   "symbol": "SRE",
   "name": "셈프라",
   "exchange": "NYS"
  },
  {
   "symbol": "XEL",
   "name": "엑셀에너지",
   "exchange": "NAS"
  },
  {
   "symbol": "VST",
   "name": "비스트라",
   "exchange": "NYS"
  },
  {
   "symbol": "ETR",
   "name": "엔터지",
   "exchange": "NYS"
  }
 ],
 "XLRE": [
  {
   "symbol": "WELL",
   "name": "웰타워",
   "exchange": "NYS"
  },
  {
   "symbol": "PLD",
   "name": "프롤로지스",
   "exchange": "NYS"
  },
  {
   "symbol": "EQIX",
   "name": "에퀴닉스",
   "exchange": "NAS"
  },
  {
   "symbol": "AMT",
   "name": "아메리칸타워",
   "exchange": "NYS"
  },
  {
   "symbol": "SPG",
   "name": "사이먼프로퍼티",
   "exchange": "NYS"
  },
  {
   "symbol": "DLR",
   "name": "디지털리얼티",
   "exchange": "NYS"
  },
  {
   "symbol": "PSA",
   "name": "퍼블릭스토리지",
   "exchange": "NYS"
  },
  {
   "symbol": "O",
   "name": "리얼티인컴",
   "exchange": "NYS"
  },
  {
   "symbol": "VTR",
   "name": "벤타스",
   "exchange": "NYS"
  },
  {
   "symbol": "CBRE",
   "name": "CBRE",
   "exchange": "NYS"
  }
 ],
 "XLB": [
  {
   "symbol": "LIN",
   "name": "린데",
   "exchange": "NAS"
  },
  {
   "symbol": "NEM",
   "name": "뉴몬트",
   "exchange": "NYS"
  },
  {
   "symbol": "ECL",
   "name": "이콜랩",
   "exchange": "NYS"
  },
  {
   "symbol": "SHW",
   "name": "셔윈윌리엄스",
   "exchange": "NYS"
  },
  {
   "symbol": "FCX",
   "name": "프리포트맥모란",
   "exchange": "NYS"
  },
  {
   "symbol": "APD",
   "name": "에어프로덕츠",
   "exchange": "NYS"
  },
  {
   "symbol": "NUE",
   "name": "뉴코",
   "exchange": "NYS"
  },
  {
   "symbol": "CRH",
   "name": "CRH",
   "exchange": "NYS"
  },
  {
   "symbol": "VMC",
   "name": "벌컨머티리얼즈",
   "exchange": "NYS"
  },
  {
   "symbol": "MLM",
   "name": "마틴마리에타",
   "exchange": "NYS"
  }
 ],
 "SOXX": [
  {
   "symbol": "TSM",
   "name": "TSMC",
   "exchange": "NYS"
  },
  {
   "symbol": "NVDA",
   "name": "엔비디아",
   "exchange": "NAS"
  },
  {
   "symbol": "AVGO",
   "name": "브로드컴",
   "exchange": "NAS"
  },
  {
   "symbol": "MU",
   "name": "마이크론",
   "exchange": "NAS"
  },
  {
   "symbol": "AMD",
   "name": "AMD",
   "exchange": "NAS"
  },
  {
   "symbol": "ASML",
   "name": "ASML",
   "exchange": "NAS"
  },
  {
   "symbol": "INTC",
   "name": "인텔",
   "exchange": "NAS"
  },
  {
   "symbol": "TXN",
   "name": "텍사스 인스트루먼트",
   "exchange": "NAS"
  },
  {
   "symbol": "AMAT",
   "name": "어플라이드 머티리얼즈",
   "exchange": "NAS"
  },
  {
   "symbol": "LRCX",
   "name": "램리서치",
   "exchange": "NAS"
  }
 ],
 "XBI": [
  {
   "symbol": "ABBV",
   "name": "애브비",
   "exchange": "NYS"
  },
  {
   "symbol": "AMGN",
   "name": "암젠",
   "exchange": "NAS"
  },
  {
   "symbol": "REGN",
   "name": "리제네론",
   "exchange": "NAS"
  },
  {
   "symbol": "MRNA",
   "name": "모더나",
   "exchange": "NAS"
  },
  {
   "symbol": "NTRA",
   "name": "나테라",
   "exchange": "NAS"
  },
  {
   "symbol": "BIIB",
   "name": "바이오젠",
   "exchange": "NAS"
  },
  {
   "symbol": "RVMD",
   "name": "레볼루션메디신",
   "exchange": "NAS"
  },
  {
   "symbol": "INSM",
   "name": "인스메드",
   "exchange": "NAS"
  },
  {
   "symbol": "UTHR",
   "name": "유나이티드테라퓨틱스",
   "exchange": "NAS"
  },
  {
   "symbol": "EXEL",
   "name": "엑셀리시스",
   "exchange": "NAS"
  }
 ],
 "IGV": [
  {
   "symbol": "MSFT",
   "name": "마이크로소프트",
   "exchange": "NAS"
  },
  {
   "symbol": "PLTR",
   "name": "팔란티어",
   "exchange": "NAS"
  },
  {
   "symbol": "PANW",
   "name": "팔로알토 네트웍스",
   "exchange": "NAS"
  },
  {
   "symbol": "ORCL",
   "name": "오라클",
   "exchange": "NYS"
  },
  {
   "symbol": "CRWD",
   "name": "크라우드스트라이크",
   "exchange": "NAS"
  },
  {
   "symbol": "FTNT",
   "name": "포티넷",
   "exchange": "NAS"
  },
  {
   "symbol": "CRM",
   "name": "세일즈포스",
   "exchange": "NYS"
  },
  {
   "symbol": "NOW",
   "name": "서비스나우",
   "exchange": "NYS"
  },
  {
   "symbol": "ADBE",
   "name": "어도비",
   "exchange": "NAS"
  },
  {
   "symbol": "SNPS",
   "name": "시놉시스",
   "exchange": "NAS"
  }
 ],
 "CIBR": [
  {
   "symbol": "GOOGL",
   "name": "알파벳",
   "exchange": "NAS"
  },
  {
   "symbol": "MSFT",
   "name": "마이크로소프트",
   "exchange": "NAS"
  },
  {
   "symbol": "AVGO",
   "name": "브로드컴",
   "exchange": "NAS"
  },
  {
   "symbol": "CSCO",
   "name": "시스코",
   "exchange": "NAS"
  },
  {
   "symbol": "PANW",
   "name": "팔로알토 네트웍스",
   "exchange": "NAS"
  },
  {
   "symbol": "ANET",
   "name": "아리스타 네트웍스",
   "exchange": "NYS"
  },
  {
   "symbol": "CRWD",
   "name": "크라우드스트라이크",
   "exchange": "NAS"
  },
  {
   "symbol": "IBM",
   "name": "IBM",
   "exchange": "NYS"
  },
  {
   "symbol": "FTNT",
   "name": "포티넷",
   "exchange": "NAS"
  },
  {
   "symbol": "NET",
   "name": "클라우드플레어",
   "exchange": "NYS"
  }
 ],
 "IYZ": [
  {
   "symbol": "SPCX",
   "name": "스페이스X",
   "exchange": "NAS"
  },
  {
   "symbol": "CSCO",
   "name": "시스코",
   "exchange": "NAS"
  },
  {
   "symbol": "ANET",
   "name": "아리스타 네트웍스",
   "exchange": "NYS"
  },
  {
   "symbol": "VZ",
   "name": "버라이즌",
   "exchange": "NYS"
  },
  {
   "symbol": "TMUS",
   "name": "T모바일",
   "exchange": "NAS"
  },
  {
   "symbol": "T",
   "name": "AT&T",
   "exchange": "NYS"
  },
  {
   "symbol": "CMCSA",
   "name": "컴캐스트",
   "exchange": "NAS"
  },
  {
   "symbol": "MSI",
   "name": "모토로라솔루션",
   "exchange": "NYS"
  },
  {
   "symbol": "LITE",
   "name": "루멘텀",
   "exchange": "NAS"
  },
  {
   "symbol": "UI",
   "name": "유비퀴티",
   "exchange": "NYS"
  }
 ],
 "FDN": [
  {
   "symbol": "GOOGL",
   "name": "알파벳",
   "exchange": "NAS"
  },
  {
   "symbol": "AMZN",
   "name": "아마존",
   "exchange": "NAS"
  },
  {
   "symbol": "SPCX",
   "name": "스페이스X",
   "exchange": "NAS"
  },
  {
   "symbol": "META",
   "name": "메타",
   "exchange": "NAS"
  },
  {
   "symbol": "CSCO",
   "name": "시스코",
   "exchange": "NAS"
  },
  {
   "symbol": "ORCL",
   "name": "오라클",
   "exchange": "NYS"
  },
  {
   "symbol": "ANET",
   "name": "아리스타 네트웍스",
   "exchange": "NYS"
  },
  {
   "symbol": "NFLX",
   "name": "넷플릭스",
   "exchange": "NAS"
  },
  {
   "symbol": "NET",
   "name": "클라우드플레어",
   "exchange": "NYS"
  },
  {
   "symbol": "CRM",
   "name": "세일즈포스",
   "exchange": "NYS"
  }
 ],
 "UFO": [
  {
   "symbol": "SPCX",
   "name": "스페이스X",
   "exchange": "NAS"
  },
  {
   "symbol": "RTX",
   "name": "RTX",
   "exchange": "NYS"
  },
  {
   "symbol": "LMT",
   "name": "록히드 마틴",
   "exchange": "NYS"
  },
  {
   "symbol": "BA",
   "name": "보잉",
   "exchange": "NYS"
  },
  {
   "symbol": "CMCSA",
   "name": "컴캐스트",
   "exchange": "NAS"
  },
  {
   "symbol": "NOC",
   "name": "노스롭그루먼",
   "exchange": "NYS"
  },
  {
   "symbol": "GRMN",
   "name": "가민",
   "exchange": "NYS"
  },
  {
   "symbol": "LHX",
   "name": "L3해리스",
   "exchange": "NYS"
  },
  {
   "symbol": "RKLB",
   "name": "로켓랩",
   "exchange": "NAS"
  },
  {
   "symbol": "ECHO",
   "name": "에코스타",
   "exchange": "NAS"
  }
 ],
 "XRT": [
  {
   "symbol": "AMZN",
   "name": "아마존",
   "exchange": "NAS"
  },
  {
   "symbol": "TJX",
   "name": "TJX",
   "exchange": "NYS"
  },
  {
   "symbol": "ROST",
   "name": "로스스토어",
   "exchange": "NAS"
  },
  {
   "symbol": "CVNA",
   "name": "카바나",
   "exchange": "NYS"
  },
  {
   "symbol": "KR",
   "name": "크로거",
   "exchange": "NYS"
  },
  {
   "symbol": "CPNG",
   "name": "쿠팡",
   "exchange": "NYS"
  },
  {
   "symbol": "DG",
   "name": "달러제너럴",
   "exchange": "NYS"
  },
  {
   "symbol": "CASY",
   "name": "케이시스",
   "exchange": "NAS"
  },
  {
   "symbol": "DLTR",
   "name": "달러트리",
   "exchange": "NAS"
  },
  {
   "symbol": "TSCO",
   "name": "트랙터서플라이",
   "exchange": "NAS"
  }
 ],
 "DRIV": [
  {
   "symbol": "GOOGL",
   "name": "알파벳",
   "exchange": "NAS"
  },
  {
   "symbol": "MSFT",
   "name": "마이크로소프트",
   "exchange": "NAS"
  },
  {
   "symbol": "NVDA",
   "name": "엔비디아",
   "exchange": "NAS"
  },
  {
   "symbol": "TSLA",
   "name": "테슬라",
   "exchange": "NAS"
  },
  {
   "symbol": "INTC",
   "name": "인텔",
   "exchange": "NAS"
  },
  {
   "symbol": "QCOM",
   "name": "퀄컴",
   "exchange": "NAS"
  },
  {
   "symbol": "GM",
   "name": "제너럴모터스",
   "exchange": "NAS"
  },
  {
   "symbol": "BE",
   "name": "블룸 에너지",
   "exchange": "NYS"
  },
  {
   "symbol": "NXPI",
   "name": "NXP",
   "exchange": "NAS"
  },
  {
   "symbol": "F",
   "name": "포드",
   "exchange": "NYS"
  }
 ],
 "AWAY": [
  {
   "symbol": "UBER",
   "name": "우버",
   "exchange": "NYS"
  },
  {
   "symbol": "BKNG",
   "name": "부킹홀딩스",
   "exchange": "NAS"
  },
  {
   "symbol": "ABNB",
   "name": "에어비앤비",
   "exchange": "NAS"
  },
  {
   "symbol": "EXPE",
   "name": "익스피디아",
   "exchange": "NAS"
  },
  {
   "symbol": "NAVN",
   "name": "나반",
   "exchange": "NAS"
  },
  {
   "symbol": "LYFT",
   "name": "리프트",
   "exchange": "NAS"
  },
  {
   "symbol": "MMYT",
   "name": "메이크마이트립",
   "exchange": "NAS"
  },
  {
   "symbol": "AGYS",
   "name": "애질리시스",
   "exchange": "NAS"
  },
  {
   "symbol": "TRVG",
   "name": "트리바고",
   "exchange": "NAS"
  },
  {
   "symbol": "TRIP",
   "name": "트립어드바이저",
   "exchange": "NAS"
  }
 ],
 "VOLT": [
  {
   "symbol": "CAT",
   "name": "캐터필러",
   "exchange": "NYS"
  },
  {
   "symbol": "GEV",
   "name": "GE 버노바",
   "exchange": "NYS"
  },
  {
   "symbol": "APH",
   "name": "암페놀",
   "exchange": "NYS"
  },
  {
   "symbol": "NEE",
   "name": "넥스트에라 에너지",
   "exchange": "NYS"
  },
  {
   "symbol": "ETN",
   "name": "이튼",
   "exchange": "NYS"
  },
  {
   "symbol": "SO",
   "name": "서던",
   "exchange": "NYS"
  },
  {
   "symbol": "PWR",
   "name": "콴타서비스",
   "exchange": "NYS"
  },
  {
   "symbol": "WMB",
   "name": "윌리엄스",
   "exchange": "NYS"
  },
  {
   "symbol": "JCI",
   "name": "존슨콘트롤즈",
   "exchange": "NYS"
  },
  {
   "symbol": "AEP",
   "name": "아메리칸일렉트릭",
   "exchange": "NAS"
  }
 ]
}''')

def us_phase(now):
    from backend.kis_broadcast_sector_etfs import _header_calendar,_NY
    mode,day,_=_header_calendar(now)
    return mode,(now.astimezone(_NY).date() if mode=="live" else day).isoformat()

def _fresh_live_prices(live):
    recent={}
    now_ms=int(time.time()*1000)
    for x in live or []:
        s=x.get("symbol");p=number(x.get("price"));stamp=x.get("received_at_ms")
        if s not in US_ETFS or not p or p<=0 or not isinstance(stamp,int) or not 0<=now_ms-stamp<=180000:continue
        if x.get("market_session") in ("after_hours_close","session_baseline"):continue
        if x.get("stale") is True and x.get("source")!="kiwoom:rest":continue
        recent[s]=p
    return recent

def _fill_missing_live_etfs(header,live,creds,request=read):
    # A missing subscription / proxy tick must not freeze all 22 ranks.
    # Reuse existing ticks; query only missing ETFs with the verified KIS
    # listing identity and prior regular close. Never fall back to old rates.
    from backend.kis_broadcast_sector_etfs import CLOSE_ETFS
    current=_fresh_live_prices(live)
    prior={x["symbol"]:x for x in header.get("items",[]) if x.get("session_date")==header.get("session_date")}
    result=list(live)
    for s in sorted(set(US_ETFS)-set(current)):
        ex=CLOSE_ETFS[s];base=number(prior.get(s,{}).get("price"))
        if not base or base<=0:continue
        try:
            d=request("/uapi/overseas-price/v1/quotations/price","HHDFS00000300",
                {"AUTH":"","EXCD":ex,"SYMB":s},creds)
            x=d.get("output") or {}
            last,reported_base=number(x.get("last")),number(x.get("base"))
            if x.get("rsym")!="D"+ex+s or not last or last<=0 or not reported_base or abs(reported_base/base-1)>.001:continue
            result.append({"symbol":s,"price":last,"received_at_ms":int(time.time()*1000),
                           "source":"kis:regular-etf-quote","stale":False})
        except (OSError,RuntimeError,ValueError,TypeError):continue
    return result

def _rows(header,mode,day,live=None):
    close_date=header.get("session_date")
    close={r["symbol"]:r for r in header.get("items",[]) if r.get("symbol") in US_ETFS and r.get("session_date")==close_date}
    if set(close)!=set(US_ETFS):raise ValueError("us_etf_close_incomplete:"+",".join(sorted(set(US_ETFS)-set(close))))
    if mode=="close" and close_date!=day:raise ValueError("us_etf_close_date_mismatch")
    recent=_fresh_live_prices(live) if mode=="live" else {}
    if mode=="live" and set(recent)!=set(US_ETFS):
        raise ValueError("us_etf_live_incomplete:"+",".join(sorted(set(US_ETFS)-set(recent))))
    result=[]
    for s,label in US_ETFS.items():
        r=close[s];p=number(r.get("price"));rate=number(r.get("change_pct"))
        if p is None or p<=0 or rate is None:raise ValueError("us_etf_bad_value")
        if mode=="live":rate=(recent[s]/p-1)*100
        result.append({"code":s,"name":label,"market_name":s+" · ETF 등락률","change_pct":rate})
    if not any(r["change_pct"] for r in result):raise ValueError("us_etf_reset")
    return sorted(result,key=lambda r:(-r["change_pct"],r["code"]))

_CLOSE_BASELINES={}

def _read_stock(stock,mode,day,creds,request=read,existing=None,reference_day=None):
    s,ex=stock["symbol"],stock["exchange"]
    # KIS regular listed equity symbols; the registry has verified exchange identity.
    if mode=="close":
        from backend.kis_broadcast_sector_etfs import _regular_header_close_row
        d=request("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",
            {"AUTH":"","EXCD":ex,"SYMB":s,"GUBN":"0","BYMD":day.replace("-",""),"MODP":"0"},creds)
        exact=_regular_header_close_row(s,ex,d,datetime.fromisoformat(day).date())
        if not exact:raise ValueError("us_stock_close_unverified")
        rate=exact["change_pct"]
        _CLOSE_BASELINES[s]=(day,exact["price"])
    else:
        # Use already subscribed center prices when an exact prior regular close was cached.
        baseline=_CLOSE_BASELINES.get(s); now_ms=int(time.time()*1000)
        tick=(existing or {}).get(s) or {};stamp=tick.get("received_at_ms")
        current=number(tick.get("price"))
        if baseline and baseline[0]==reference_day and baseline[1]>0 and current and current>0 and isinstance(stamp,int) and 0<=now_ms-stamp<=180000 and not tick.get("stale") and tick.get("market_session") not in ("after_hours_close","session_baseline"):
            return {"symbol":s,"name":stock["name"],"change_pct":(current/baseline[1]-1)*100}
        d=request("/uapi/overseas-price/v1/quotations/price","HHDFS00000300",
            {"AUTH":"","EXCD":ex,"SYMB":s},creds)
        x=d.get("output") or {}
        if x.get("rsym")!="D"+ex+s:raise ValueError("us_stock_identity_mismatch")
        base,p,reported=number(x.get("base")),number(x.get("last")),number(x.get("rate"))
        if base is None or p is None or reported is None or min(base,p)<=0:raise ValueError("us_stock_price_incomplete")
        rate=(p/base-1)*100
        if abs(rate-reported)>.03:raise ValueError("us_stock_rate_mismatch")
        if reference_day:_CLOSE_BASELINES[s]=(reference_day,base)
    return {"symbol":s,"name":stock["name"],"change_pct":rate}

def rank_us(header,live,mode,day,quote):
    ranks=_rows(header,mode,day,live)
    count=len(ranks)
    # Same stock in multiple ETFs needs only one quote.
    memo={}
    def members(row,i,descending):
        candidates=US_HOLDINGS[row["code"]]
        results=[]
        for stock in candidates:
            symbol=stock["symbol"]
            if symbol not in memo:
                try:memo[symbol]=quote(stock)
                except Exception:memo[symbol]=None
            if memo[symbol] is not None:results.append(memo[symbol])
        
        selected=sorted(results,key=lambda x:((-x["change_pct"] if descending else x["change_pct"]),x["symbol"]))[:3]
        return {**row,"rank":i,"stocks":selected,"registered_count":len(candidates),"member_valid_count":len(results)}
    strong=[members(x,i+1,True) for i,x in enumerate(ranks[:3])]
    weak=[members(x,count-i,False) for i,x in enumerate(reversed(ranks[-3:]))]
    return strong,weak

def build_us(now):
    from backend.kis_broadcast_sector_etfs import header_snapshot,snapshot
    from backend.kiwoom_us_top20_api import _get_us_industry_etf_quotes,_industry_snapshot
    mode,day=us_phase(now)
    header=header_snapshot(now)
    live=[];existing={}
    if mode=="live":
        live=_get_us_industry_etf_quotes()+snapshot()
        existing={r["symbol"]:r for r in _industry_snapshot() if r.get("symbol")}
    creds=auth()
    if mode=="live":live=_fill_missing_live_etfs(header,live,creds)
    strong,weak=rank_us(header,live,mode,day,lambda stock:_read_stock(stock,mode,day,creds,existing=existing,reference_day=header.get("session_date")))
    partial=any(x["member_valid_count"]!=x["registered_count"] for x in strong+weak)
    return {"ok":True,"market":"us","source":US_SOURCE,"mode":mode,"session_date":day,
        "as_of":now.isoformat(),"fetched_at":now.isoformat(),"stale":False,
        "sector_count":len(US_ETFS),"valid_count":len(US_ETFS),"registry_as_of":REGISTERED_ON,
        "items":strong,"weak_items":weak,"partial":False,"members_partial":partial}

def us_snapshot():
    # Only while the board is open; at most 6 selected funds * 10 registered
    # members, deduplicated, every five minutes. Closed session cached once.
    return cached("us",US_SOURCE,len(US_ETFS),us_phase,build_us,ttl=300)
