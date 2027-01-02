"""One registered sector-map selection, no quote fetching and no AI.
Verified source caps are selection evidence only; published prices, changes and
US market-cap values continue to come from the existing broker quote pipeline.
"""
import json
import math
import re
from pathlib import Path

MAP_PATH = Path(__file__).resolve().parents[1] / "data" / "sector_map_representatives_v2.json"
GROUPS = (
    ("information_technology","정보기술","XLK"),
    ("communication_services","커뮤니케이션","XLC"),
    ("consumer_discretionary","경기소비재","XLY"),
    ("finance","금융","XLF"),("healthcare","헬스케어","XLV"),
    ("industrials","산업재","XLI"),("consumer_staples","필수소비재","XLP"),
    ("energy","에너지","XLE"),("materials","기초소재","XLB"),
    ("utilities","유틸리티","XLU"),("real_estate","부동산","XLRE"),
)
KR_TWO = {"에너지","유틸리티","부동산"}
# Explicit exclusions from the news map only, not the stock classification master.
US_MAP_EXCLUDED_SYMBOLS = frozenset(["RTX","CAT","LIN","WELL","NEE","COP","SCCO","PLD","NEM","SO","EQIX","DUK"])

def load_registry(path=MAP_PATH):
    """Accept exactly eleven named sectors and unique registered representatives."""
    try:
        if path.stat().st_size > 100000:
            return None
        data=json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != 1 or not isinstance(data.get("as_of"),str):
            return None
        rows=data.get("groups")
        if not isinstance(rows,list) or len(rows)!=11:
            return None
        seen={"KR":set(),"US":set()}
        for row,(key,label,etf) in zip(rows,GROUPS):
            if (row.get("key"),row.get("label"),row.get("us_etf"))!=(key,label,etf):
                return None
            for market in ("KR","US"):
                stocks=row.get(market)
                count=2 if market=="KR" and label in KR_TWO else 3
                if not isinstance(stocks,list) or len(stocks)!=count:return None
                prev=math.inf
                for stock in stocks:
                    sym=stock.get("ticker")
                    cap=stock.get("market_cap")
                    name=stock.get("name")
                    if not (isinstance(sym,str) and
                            re.fullmatch(r"[0-9][A-Z0-9]{5}" if market=="KR" else r"[A-Z][A-Z0-9.\-]{0,14}",sym)
                            and sym not in seen[market]
                            and stock.get("sector")==label
                            and isinstance(stock.get("industry"),str) and stock["industry"]
                            and stock.get("exchange") in ({"KRX"} if market=="KR" else {"ND","NY","NA"})
                            and isinstance(name,str) and 0<len(name)<=80
                            and type(cap) in (int,float) and math.isfinite(cap) and 0<cap<=prev):
                        return None
                    prev=cap;seen[market].add(sym)
        return data if len(seen["US"])==33 and len(seen["KR"])==30 else None
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        return None

def korean_selection(registry=None):
    registry=registry if registry is not None else load_registry()
    if not registry:return None
    return {"version":2,"as_of":registry["as_of"],"taxonomy_version":registry["taxonomy_version"],"groups":[
        {"label":row["label"],"stocks":[{"ticker":s["ticker"],"name":s["name"],"market_cap":s["market_cap"]} for s in row["KR"]]}
        for row in registry["groups"]]}

def us_roster(registry=None):
    registry=registry if registry is not None else load_registry()
    return {row["key"]:{s["ticker"]:s["exchange"] for s in row["US"] if s["ticker"] not in US_MAP_EXCLUDED_SYMBOLS} for row in registry["groups"]} if registry else None

# Separate display membership, matching the owner's actual HTS cap-map sample.
# The registered eleven-sector taxonomy and its stock associations stay intact.
HTS_KR_MAP_PATH = Path(__file__).resolve().parents[1] / "data" / "kr_hts_cap30_presentation_20270102.json"
LEGACY_US_CAP_PATH = Path(__file__).resolve().parents[1] / "data" / "us_legacy_map_cap_reference_20270102.json"
HTS_KR_GROUPS = (("반도체",2),("금융·디지털자산",7),("지주·복합기업",4),("정보기술",3),("산업재",3),("소비·유통",3),("에너지·전력",3),("헬스케어",2),("소재·2차전지",2),("커뮤니케이션",1))


def korean_hts_presentation(path=HTS_KR_MAP_PATH):
    try:
        if path.stat().st_size>64000:return None
        data=json.loads(path.read_text(encoding="utf-8"))
        if data.get("view")!="hts-cap30-presentation" or data.get("version")!=1 or data.get("cap_currency")!="USD" or not data.get("as_of"):return None
        rows=data["groups"];seen=set()
        if len(rows)!=len(HTS_KR_GROUPS):return None
        for row,(label,count) in zip(rows,HTS_KR_GROUPS):
            if row.get("label")!=label or len(row.get("stocks",[]))!=count:return None
            previous=math.inf
            for stock in row["stocks"]:
                code=stock["ticker"];name=stock["name"];cap=stock["market_cap"]
                if not isinstance(code,str) or not re.fullmatch(r"[0-9][A-Z0-9]{5}",code) or code in seen or not isinstance(name,str) or not name.strip() or type(cap) not in (int,float) or not math.isfinite(cap) or not 0<cap<=previous:return None
                seen.add(code);previous=cap
        return data if len(seen)==30 else None
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        return None


def us_legacy_cap_reference(path=LEGACY_US_CAP_PATH):
    """Verified dated market-cap metadata for the three missing old map slots."""
    try:
        if path.stat().st_size>8192:return {}
        data=json.loads(path.read_text(encoding="utf-8"));caps=data["caps"]
        if data.get("cap_currency")!="USD" or not data.get("as_of") or set(caps)!={"KO","LNG","VRT"}:return {}
        if not all(type(v) in (int,float) and math.isfinite(v) and 0<v<1e15 for v in caps.values()):return {}
        return {"caps":caps,"as_of":data["as_of"]}
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        return {}

US_CAP30_MAP_PATH = Path(__file__).resolve().parents[1] / "data" / "us_cap30_presentation_20270102.json"
US_CAP30_GROUP_KEYS = ("software","semiconductors","healthcare","energy","communication","finance","consumer_staples","industrials","consumer_discretionary")


def us_cap30_presentation(path=US_CAP30_MAP_PATH):
    """Owner-approved 30-stock view plus existing separate Bitcoin representatives."""
    try:
        if path.stat().st_size>64000:return None
        data=json.loads(path.read_text(encoding="utf-8"))
        if data.get("version")!=1 or not data.get("as_of"):return None
        groups=data["groups"];btc=data["supplemental_bitcoin"];seen=set();ranks=set()
        if tuple(g["key"] for g in groups)!=US_CAP30_GROUP_KEYS or btc["key"]!="bitcoin_related":return None
        if [s["ticker"] for s in btc["stocks"]]!=["MSTR","COIN","IREN"]:return None
        for g in groups+[btc]:
            if not g["stocks"] or not isinstance(g["label"],str):return None
            for stock in g["stocks"]:
                ticker=stock["ticker"];name=stock["name"];cap=stock["market_cap_usd"]
                if not isinstance(ticker,str) or not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}",ticker) or ticker in seen or ticker in US_MAP_EXCLUDED_SYMBOLS or ticker=="HOOD" or not isinstance(name,str) or not name.strip() or stock["exchange"] not in ("ND","NY","NA") or type(cap) not in (float,int) or not math.isfinite(cap) or cap<=0:return None
                seen.add(ticker)
                if g is not btc:
                    rank=stock["rank"]
                    if type(rank)!=int or rank in ranks:return None
                    ranks.add(rank)
        return data if len(seen)==33 and ranks==set(range(1,31)) else None
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        return None
