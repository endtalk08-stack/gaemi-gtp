"""Pure, non-production ETF membership and rank rules for review.
No model calls, requests, persistence, or publication. See docs before wiring.
ETF membership is never a company's primary industry classification.
"""
from dataclasses import dataclass
from datetime import date
from math import isfinite

BASE_ETFS = ("XLK", "XLV", "XLF", "XLY", "XLC", "XLI", "XLP", "XLE", "XLU", "XLRE", "XLB")
NARROW_ETFS = ("SOXX", "XBI", "IGV", "CIBR", "IYZ", "FDN", "UFO", "XRT", "DRIV", "AWAY", "VOLT")
SECTOR_ETFS = BASE_ETFS + NARROW_ETFS

def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v)

def iso_day(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False

def validate_registry(records, session_day, *, commercial_approved=False):
    """Fail closed for publication on partial, future, stale, or duplicate evidence.
    An internal review can cover partial data; no live consumer may use that as a full registry.
    """
    if not commercial_approved:
        raise ValueError("data_usage_not_approved")
    if not iso_day(session_day):
        raise ValueError("invalid_session")
    if not isinstance(records, list) or len(records) != len(SECTOR_ETFS):
        raise ValueError("incomplete_sector_registry")
    keys = [r.get("etf") for r in records]
    if set(keys) != set(SECTOR_ETFS) or len(keys) != len(set(keys)):
        raise ValueError("invalid_sector_set")
    by_symbol = {}
    for r in records:
        etf, asof, source = r["etf"], r.get("holdings_as_of"), r.get("source")
        if r.get("complete") is not True or not iso_day(asof) or asof > session_day:
            raise ValueError("unverified_holdings:"+etf)
        if (date.fromisoformat(session_day)-date.fromisoformat(asof)).days > 7:
            raise ValueError("stale_holdings:"+etf)
        if not isinstance(source,str) or not source.startswith("https://") or not r.get("source_verified"):
            raise ValueError("missing_holdings_source:"+etf)
        members = r.get("members")
        if not isinstance(members, list) or not members or r.get("member_count") != len(members):
            raise ValueError("incomplete_members:"+etf)
        seen = set()
        for member in members:
            symbol, exchange = member.get("symbol"), member.get("exchange")
            if not isinstance(symbol,str) or not symbol.strip() or not isinstance(exchange,str) or not exchange:
                raise ValueError("invalid_member:"+etf)
            key=(exchange,symbol)
            if key in seen: raise ValueError("duplicate_member:"+etf)
            seen.add(key)
            if member.get("asset_type")!="equity" or member.get("listing_verified") is not True:
                continue
            by_symbol.setdefault(key,set()).add(etf)
    return {k:tuple(e for e in SECTOR_ETFS if e in v) for k,v in by_symbol.items()}

def company_labels(membership):
    """A broad Select Sector membership may identify the broad sector.
    Narrow holdings are related exposures only; unknown or conflicting remains unclassified.
    """
    base=[e for e in BASE_ETFS if e in membership]
    return {"primary_sector_etf":base[0] if len(base)==1 else None,
            "related_etfs":[e for e in SECTOR_ETFS if e in membership],
            "primary_status":"verified_broad" if len(base)==1 else "conflict" if base else "unclassified"}

def rank_sectors(quotes, session_day):
    """Exactly the fixed 22 ETFs; real, same-session rates. Negative returns never become 'strong'."""
    if not iso_day(session_day): raise ValueError("invalid_session")
    if len(quotes)!=len(SECTOR_ETFS) or {q.get("ticker") for q in quotes}!=set(SECTOR_ETFS):
        raise ValueError("incomplete_quotes")
    for q in quotes:
        if q.get("session_date")!=session_day or q.get("verified") is not True or not finite(q.get("change_pct")) or not finite(q.get("turnover_usd")) or q["turnover_usd"]<0:
            raise ValueError("unverified_quote")
    ranked=sorted(quotes,key=lambda q:(-q["change_pct"],-q["turnover_usd"],q["ticker"]))
    ranked=[{**q,"rank":i+1} for i,q in enumerate(ranked)]
    strong=[q for q in ranked if q["change_pct"]>0][:3]
    weak=[q for q in reversed(ranked) if q["change_pct"]<0][:3]
    return {"session_date":session_day,"all":ranked,"strong":strong,"weak":weak}

ELIGIBLE_PRODUCT_TYPES={"sector_equity","industry_equity","theme_equity","commodity_unlevered","crypto_unlevered"}
def rank_theme_candidates(quotes, product_registry, session_day, expected_universe=None, limit=3):
    """Sort the full measured universe first; restrict claims to reviewed fund mandates.
    Unknown products above a candidate block a claim of an all-market top rank.
    Quotes and reviewed classifications are separate; never classify with a model or name guess.
    """
    if not iso_day(session_day):raise ValueError("invalid_session")
    if len({q.get("ticker") for q in quotes})!=len(quotes):raise ValueError("duplicate_quote")
    clean=[]
    for q in quotes:
        if q.get("verified") is not True or q.get("session_date")!=session_day or not finite(q.get("change_pct")):
            raise ValueError("invalid_theme_quote")
        clean.append(q)
    covered=set(q["ticker"] for q in clean)
    universe_complete=expected_universe is not None and covered==set(expected_universe)
    def classify(q):
        rec=product_registry.get(q["ticker"])
        if not rec or rec.get("verified") is not True or not str(rec.get("source","")).startswith("https://"):
            return None
        if rec.get("product_type") not in ELIGIBLE_PRODUCT_TYPES or rec.get("leveraged") is True or rec.get("inverse") is True or rec.get("single_stock") is True:
            return False
        return rec.get("theme_id") or None
    def side(reverse):
        valid=[];unresolved=[];seen=set()
        rank=sorted((q for q in clean if (q["change_pct"]>0 if reverse else q["change_pct"]<0)),
                    key=lambda q:(-q["change_pct"] if reverse else q["change_pct"],q["ticker"]))
        for i,q in enumerate(rank,1):
            theme=classify(q)
            if theme is None:unresolved.append(q["ticker"]);continue
            if theme is False or theme in seen:continue
            seen.add(theme);valid.append({**q,"theme_id":theme,"all_etf_rank":i,"unreviewed_above":len(unresolved),
                    "claim_full_rank":universe_complete and not unresolved})
            if len(valid)>=limit:break
        return valid,unresolved
    up,up_unknown=side(True);down,down_unknown=side(False)
    return {"universe_complete":universe_complete,"measured":len(clean),"up":up,"down":down,
            "unreviewed_above_or_within_up":up_unknown,"unreviewed_above_or_within_down":down_unknown}
