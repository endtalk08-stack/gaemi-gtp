"""US companies shown in the earnings calendar, with their Korean names (fixed list, no AI).

The TradingView earnings calendar's market=america also returns foreign companies listed in the
US (Canadian banks, Toyota, Alibaba ...), and it has no headquarters field. So the calendar asks
for the whole US market once and keeps only these tickers (any exchange). TSMC and ASML are the
only non-US companies kept: they trade with US chip stocks.
"""
import re

KO = {
    "AAPL": "애플", "MSFT": "마이크로소프트", "NVDA": "엔비디아", "GOOGL": "알파벳", "GOOG": "알파벳",
    "AMZN": "아마존", "META": "메타", "TSLA": "테슬라", "AVGO": "브로드컴", "BRK.B": "버크셔 해서웨이", "BRK.A": "버크셔 해서웨이",
    "TSM": "TSMC", "LLY": "일라이 릴리", "JPM": "JP모건", "V": "비자", "MA": "마스터카드", "WMT": "월마트",
    "XOM": "엑손모빌", "UNH": "유나이티드헬스", "ORCL": "오라클", "COST": "코스트코", "HD": "홈디포",
    "PG": "P&G", "JNJ": "존슨앤드존슨", "NFLX": "넷플릭스", "BAC": "뱅크오브아메리카", "ABBV": "애브비",
    "CRM": "세일즈포스", "KO": "코카콜라", "AMD": "AMD", "CVX": "셰브론", "MRK": "머크", "PEP": "펩시코",
    "ADBE": "어도비", "TMO": "써모피셔", "CSCO": "시스코", "ACN": "액센츄어", "MCD": "맥도날드",
    "LIN": "린데", "ABT": "애보트", "WFC": "웰스파고", "PLTR": "팔란티어", "IBM": "IBM", "QCOM": "퀄컴",
    "INTU": "인튜이트", "TXN": "텍사스 인스트루먼트", "DIS": "디즈니", "GE": "GE 에어로스페이스",
    "CAT": "캐터필러", "AMGN": "암젠", "AMAT": "어플라이드 머티리얼즈", "NOW": "서비스나우", "PM": "필립모리스",
    "ISRG": "인튜이티브 서지컬", "GS": "골드만삭스", "MS": "모건스탠리", "UBER": "우버", "BKNG": "부킹홀딩스",
    "VZ": "버라이즌", "T": "AT&T", "PFE": "화이자", "RTX": "RTX", "HON": "하니웰", "SPGI": "S&P 글로벌",
    "LOW": "로우스", "NEE": "넥스트에라 에너지", "UNP": "유니언 퍼시픽", "BLK": "블랙록", "MU": "마이크론",
    "LRCX": "램리서치", "KLAC": "KLA", "ANET": "아리스타 네트웍스", "PANW": "팔로알토 네트웍스",
    "CRWD": "크라우드스트라이크", "ADI": "아날로그 디바이스", "INTC": "인텔", "SBUX": "스타벅스",
    "NKE": "나이키", "BA": "보잉", "DE": "디어", "C": "씨티그룹", "SCHW": "찰스 슈왑", "MDT": "메드트로닉",
    "GILD": "길리어드", "LMT": "록히드 마틴", "MRVL": "마벨", "SNOW": "스노우플레이크", "SHOP": "쇼피파이",
    "ARM": "Arm", "SMCI": "슈퍼마이크로", "COIN": "코인베이스", "MSTR": "스트래티지", "HOOD": "로빈후드",
    "DELL": "델", "HPQ": "HP", "HPE": "HPE", "ZS": "지스케일러", "DDOG": "데이터독", "MDB": "몽고DB",
    "WDAY": "워크데이", "ADSK": "오토데스크", "SNPS": "시놉시스", "CDNS": "케이던스", "FTNT": "포티넷",
    "ABNB": "에어비앤비", "PYPL": "페이팔", "TGT": "타깃", "DG": "달러제너럴", "DLTR": "달러트리",
    "LULU": "룰루레몬", "KR": "크로거", "GIS": "제너럴밀스", "CPB": "캠벨", "ASML": "ASML", "ANT": "앤트로픽",
    "SPCX": "스페이스X", "AXON": "액손", "APP": "앱러빈", "CEG": "컨스텔레이션 에너지", "VST": "비스트라",
    "AVAV": "에어로바이런먼트", "IONQ": "아이온큐", "RKLB": "로켓랩", "CRWV": "코어위브", "SNDK": "샌디스크",
    "WDC": "웨스턴디지털", "STX": "씨게이트", "ON": "온세미", "NXPI": "NXP", "MCHP": "마이크로칩",
}


def name_for(symbol, description):
    """'NASDAQ:NVDA', 'NVIDIA Corporation' -> '엔비디아'; unknown -> 'NVIDIA'."""
    ticker = (symbol or "").split(":")[-1]
    if ticker in KO:
        return KO[ticker]
    short = re.sub(r"[,.]?\s+(Inc|Corp|Corporation|Company|Co|Ltd|Limited|plc|PLC|Holdings?|Group|N\.V|S\.A|AG|SE|"
                   r"Class [A-C]|Common Stock|Incorporated|\(The\))\.?(?=\s|$)", "", description or ticker).strip(" ,.")
    return short[:24] or ticker

