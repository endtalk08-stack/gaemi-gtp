"""Read-only Kiwoom domestic lookup rank (ka00198) and batched quotes (ka10095)."""
from datetime import datetime, timezone, timedelta
import re

import requests

from backend.providers.kiwoom_us_quotes import (
    KiwoomReadOnlyError, issue_access_token, wait_for_us_read_slot,
)

URL = "https://api.kiwoom.com/api/dostk/stkinfo"
RANK_ID = "ka00198"
QUOTE_ID = "ka10095"
KST = timezone(timedelta(hours=9))
CODE = re.compile(r"[0-9][A-Z0-9]{5}")


def _call(tr, body, token, post):
    wait_for_us_read_slot()  # Use the existing conservative Kiwoom read spacing.
    try:
        res = post(URL, json=body, headers={
            "Content-Type": "application/json;charset=UTF-8",
            "Authorization": "Bearer " + token,
            "api-id": tr,
        }, timeout=(2, 4), allow_redirects=False)
        if res.status_code != 200:
            raise KiwoomReadOnlyError("kr_popular_http_failure")
        data = res.json()
    except (requests.RequestException, ValueError):
        raise KiwoomReadOnlyError("kr_popular_transport_failure") from None
    if not isinstance(data, dict) or str(data.get("return_code")) not in {"0", "0000"}:
        raise KiwoomReadOnlyError("kr_popular_request_rejected")
    return data


def _symbol(value):
    result = str(value or "").strip().upper()
    if result.startswith("A") and len(result) == 7:
        result = result[1:]
    return result if CODE.fullmatch(result) else None


def _number(value):
    value = str(value if value is not None else "").strip().replace(",", "")
    if not re.fullmatch(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,6})?", value):
        return None
    out = float(value)
    return int(out) if out.is_integer() else out


def parse_ranks(records):
    result, codes, ranks = [], set(), set()
    for row in records if isinstance(records, list) else []:
        if not isinstance(row, dict):
            continue
        symbol = _symbol(row.get("stk_cd"))
        name = str(row.get("stk_nm") or "").strip()
        rank = _number(row.get("bigd_rank"))
        if (not symbol or symbol in codes or not name or len(name) > 80 or
                type(rank) is not int or not 1 <= rank <= 10 or rank in ranks):
            continue
        codes.add(symbol)
        ranks.add(rank)
        result.append({"rank": rank, "symbol": symbol, "name": name})
    return sorted(result, key=lambda row: row["rank"])


def parse_quotes(records):
    quote_by_symbol = {}
    for row in records if isinstance(records, list) else []:
        if not isinstance(row, dict):
            continue
        symbol = _symbol(row.get("stk_cd"))
        price = _number(row.get("cur_prc"))
        rate = _number(row.get("flu_rt"))
        sign = str(row.get("pred_pre_sig") or "").strip()
        if rate is not None:
            if sign in {"4", "5"}:
                rate = -abs(rate)
            elif sign in {"1", "2"}:
                rate = abs(rate)
        date = str(row.get("dt") or "").strip()
        clock = str(row.get("cntr_tm") or "").strip()
        quote_at = None
        if re.fullmatch(r"[0-9]{8}", date) and re.fullmatch(r"[0-9]{6}", clock):
            try:
                quote_at = datetime.strptime(date + clock, "%Y%m%d%H%M%S").replace(tzinfo=KST).isoformat()
            except ValueError:
                pass
        if symbol and price not in (None, 0):
            quote_by_symbol[symbol] = {
                "price": abs(price), "change_pct": rate, "quote_at": quote_at,
            }
    return quote_by_symbol


def fetch_kr_popular(*, token=None, post=None):
    """Two REST calls total (one ranking, one designated-symbol quote batch)."""
    post = post or requests.post
    token = token or issue_access_token()
    rank_doc = _call(RANK_ID, {"qry_tp": "1"}, token, post)
    ranks = parse_ranks(rank_doc.get("item_inq_rank"))
    if not ranks:
        raise KiwoomReadOnlyError("kr_popular_empty_rank")
    rank_times = []
    for raw in rank_doc.get("item_inq_rank", []):
        if not isinstance(raw, dict):
            continue
        value = str(raw.get("dt") or "") + str(raw.get("tm") or "")
        if re.fullmatch(r"[0-9]{14}", value):
            try:
                rank_times.append(datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=KST))
            except ValueError:
                pass
    try:
        quote_doc = _call(QUOTE_ID, {"stk_cd": "|".join(x["symbol"] for x in ranks)}, token, post)
        quotes = parse_quotes(quote_doc.get("atn_stk_infr"))
    except KiwoomReadOnlyError:
        quotes = {}
    empty = {"price": None, "change_pct": None, "quote_at": None}
    return {
        "ok": True, "source": "kiwoom", "window": "1m", "currency": "KRW",
        "captured_at": datetime.now(KST).isoformat(),
        "rank_as_of": max(rank_times).isoformat() if rank_times else None,
        "items": [{**x, **quotes.get(x["symbol"], empty)} for x in ranks],
    }
