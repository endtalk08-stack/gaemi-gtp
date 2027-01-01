"""Draft, pure registry adapter. No provider calls, writes, or production imports.
One industry ID for price, memberships and news. Never infer affiliation from an article.
"""
from __future__ import annotations
from collections import defaultdict
from math import isfinite

def make_tree(groups, nodes):
    ids={r["id"]:dict(r) for r in [*groups,*nodes]}
    if len(ids)!=len(groups)+len(nodes):
        raise ValueError("duplicate_industry_id")
    for node in nodes:
        if node["parent_id"] not in ids or node["parent_id"]==node["id"]:
            raise ValueError("invalid_industry_parent")
        visited={node["id"]}
        cursor=node["parent_id"]
        while cursor:
            if cursor in visited:
                raise ValueError("industry_cycle")
            visited.add(cursor)
            cursor=ids[cursor].get("parent_id")
    return ids

def registered_memberships(tree, company_rows):
    """Use existing verified IDs, never the article model's free text.
    Unknown IDs stay unassigned; a cross-industry business exposure is an explicit relation.
    """
    by_industry=defaultdict(dict)
    missing=[]
    for row in company_rows:
        market=row.get("market")
        ticker=row.get("ticker")
        if market not in ("kr","us") or not ticker:
            missing.append(row)
            continue
        for iid in dict.fromkeys([row.get("primary_sector_id"),*row.get("theme_ids",[])]):
            if iid not in tree:
                if iid:missing.append({"ticker":ticker,"market":market,"industry_id":iid})
                continue
            by_industry[iid][(market,ticker)]={"ticker":ticker,"market":market,"industry_id":iid,"relation":"registered_business"}
    return {k:list(v.values()) for k,v in by_industry.items()},missing

def sector_rank(approved_proxies, quotes, market, session_date):
    """Only explicit non-leveraged, comparable, approved proxy entries can be ranked.
    Missing quote means incomplete snapshot, NOT zero return or a valid partial board.
    """
    links=[r for r in approved_proxies if r["market"]==market and r.get("rank_approved") is True]
    seen=set()
    ranked=[]
    missing=[]
    for link in links:
        iid,ticker=link["industry_id"],link["ticker"]
        if iid in seen or link.get("leverage",1)!=1 or link.get("asset_type")!="equity":
            raise ValueError("non_comparable_or_duplicate_proxy")
        seen.add(iid)
        q=quotes.get((market,ticker),{})
        rate=q.get("change_pct")
        if q.get("session_date")!=session_date or type(rate) not in (float,int) or not isfinite(rate):
            missing.append(iid)
            continue
        ranked.append({"industry_id":iid,"ticker":ticker,"change_pct":rate})
    if missing or not links:
        return {"ok":False,"missing":missing,"items":[],"scope_count":len(links)}
    ranked.sort(key=lambda x:(-x["change_pct"],x["industry_id"]))
    return {"ok":True,"missing":[],"scope_count":len(links),"items":[dict(row,rank=i+1) for i,row in enumerate(ranked)]}

def related_news(industry_id, rows, company_memberships):
    """Stock membership is registered; direct industry articles use an explicit ID."""
    known={(m["market"],m["ticker"]) for m in company_memberships.get(industry_id,[])}
    dedup={}
    for row in rows:
        target=set((x["market"],x["ticker"]) for x in row.get("registered_stock_targets",[]))
        if row.get("industry_id")==industry_id or known.intersection(target):
            dedup[row["id"]]=row
    return list(dedup.values())
