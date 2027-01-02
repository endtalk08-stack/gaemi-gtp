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
