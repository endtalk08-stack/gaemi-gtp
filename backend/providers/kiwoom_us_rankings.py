"""US stock trading-value Top 20 from Kiwoom REST usa20540 only.

Read-only public market TR; never access account/order paths.
Do not interpret absent field values, signed Kiwoom prices, or exchange codes.
"""
import math
import re

import requests

from backend.providers.kiwoom_us_quotes import issue_access_token, KiwoomReadOnlyError

US_RANKING_PATH = "https://api.kiwoom.com/api/us/rkinfo"
RANKING_ID = "usa20540"
RANKING_REQUEST = {
    "stex_tp": "0", "inds_cd": "000", "stk_tp": "1",
    "trde_qty_tp": "0", "stk_cnd": "0",
    "pric_cnd": "0", "trde_prica_cnd": "0",
}
# Response result_list includes these fields per official Kiwoom usa20540.
FIELDS = ("rank", "stex_tp", "stk_cd", "stk_nm", "stk_enm",
          "cur_prc", "pred_pre_sig", "pred_pre", "flu_rt",
          "acc_trde_qty", "pred_trde_qty", "trde_prica")
EXCHANGES = {"ND", "NY", "NA"}
EXCHANGE_CODES = {"1": "NY", "2": "ND", "3": "NA"}

def _num(raw):
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(str(raw).strip().replace(",", "").replace("+", "").replace("%", ""))
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None

def _nonnegative(raw):
    value = _num(raw)
    return value if value is not None and value >= 0 else None

def _normalize_row(record, position):
    if isinstance(record, (list, tuple)):
        record = dict(zip(FIELDS, record))
    if not isinstance(record, dict):
        return None
    code = str(record.get("stk_cd") or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9.\\-]{1,20}", code):
        return None
    exchange_code = str(record.get("stex_tp") or "").strip().upper()
    exchange = EXCHANGE_CODES.get(exchange_code, exchange_code)
    if exchange not in EXCHANGES:
        return None
    # Prefer official Korean display name, fall back to English.
    name = str(record.get("stk_nm") or record.get("stk_enm") or "").strip()
    if not name or len(name) > 80:
        return None
    try:
        rank = int(str(record.get("rank") or position).strip())
    except (TypeError, ValueError):
        rank = position
    price = _num(record.get("cur_prc"))
    return {
        "rank": rank if rank > 0 else position,
        "symbol": code,
        "name": name,
        "english_name": str(record.get("stk_enm") or "").strip()[:80],
        "exchange": exchange,
        "price": abs(price) if price not in (None, 0) else None,
        "change_pct": _num(record.get("flu_rt")),
        "trading_value": (lambda v: v * 1000 if v is not None else None)(
            _nonnegative(record.get("trde_prica"))),  # Kiwoom usa20540: USD thousands
        "trading_value_raw": _nonnegative(record.get("trde_prica")),
        "volume": _nonnegative(record.get("acc_trde_qty")),
        "industry": None,
        "source": "kiwoom",
    }

def _fetch_rank_page(access_token, *, next_key=None, timeout=10):
    """Read one usa20540 page using the existing ranking request."""
    headers = {"Content-Type": "application/json;charset=UTF-8",
               "authorization": "Bearer " + access_token, "api-id": RANKING_ID}
    if next_key is not None:
        headers.update({"cont-yn": "Y", "next-key": next_key})
    try:
        response = requests.post(
            US_RANKING_PATH, json=RANKING_REQUEST,
            headers=headers,
            timeout=timeout, allow_redirects=False,
        )
        if response.status_code != 200:
            raise KiwoomReadOnlyError("kiwoom_rank_http_" + str(response.status_code))
        data = response.json()
    except (requests.RequestException, ValueError):
        raise KiwoomReadOnlyError("kiwoom_rank_transport_error") from None
    if not isinstance(data, dict):
        raise KiwoomReadOnlyError("kiwoom_rank_response_invalid")
    code = str(data.get("return_code", 0))
    if code not in ("0", "0000"):
        safe = code if re.fullmatch(r"-?[0-9]{1,6}", code) else "unknown"
        raise KiwoomReadOnlyError("kiwoom_rank_rejected_code_" + safe)
    records = data.get("result_list")
    if not isinstance(records, list):
        raise KiwoomReadOnlyError("kiwoom_rank_records_missing")
    return records, response.headers.get("cont-yn", ""), response.headers.get("next-key", "")


def _top20_from_records(records, limit=20):
    rows = []
    seen = set()
    for record in records:
        row = _normalize_row(record, len(rows) + 1)
        if row and row["symbol"] not in seen:
            seen.add(row["symbol"])
            rows.append(row)
        if len(rows) >= limit:
            break
    if not rows:
        raise KiwoomReadOnlyError("kiwoom_rank_records_empty")
    # Maintain original provider sort, never reorder by nullable/truncated price.
    for index, row in enumerate(rows):
        row["rank"] = index + 1
    return rows


def fetch_us_trading_value_top(limit=20, *, token=None):
    """Preserve existing TOP20 consumers and their one-page behavior."""
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("invalid_rank_limit")
    records, cont, _ = _fetch_rank_page(token or issue_access_token())
    rows = _top20_from_records(records, limit)
    # Observe the existing request only. Never log keys or response data.
    try:
        top100 = _strict_top100(records)
        complete = bool(top100 and [r["symbol"] for r in top100[:20]] ==
                        [r["symbol"] for r in rows])
        print("KIWOOM_US_RANK_PAGE_ROWS=" + str(len(records)) +
              " TOP100_COMPLETE=" + ("yes" if complete else "no") +
              " CONTINUATION=" + ("yes" if cont.upper() == "Y" else "no"), flush=True)
    except Exception:
        # Diagnostics must not change the existing TOP20 result.
        pass
    return rows


def _strict_top100(records):
    """Accept only explicit source ranks 1..100 and unique ticker identities."""
    rows, seen = [], set()
    for record in records[:100]:
        if isinstance(record, (list, tuple)):
            record = dict(zip(FIELDS, record))
        if not isinstance(record, dict):
            return None
        try:
            rank = int(str(record.get("rank")).strip())
        except (TypeError, ValueError):
            return None
        row = _normalize_row(record, len(rows) + 1)
        if (row is None or rank != len(rows) + 1 or row["symbol"] in seen):
            return None
        seen.add(row["symbol"])
        rows.append({key: row[key] for key in ("rank", "symbol", "name", "exchange")})
    return rows if len(rows) == 100 else None


def fetch_us_trading_value_first(*, token=None):
    """Return existing TOP20 and continuation state from one request."""
    access_token = token or issue_access_token()
    first, cont, key = _fetch_rank_page(access_token)
    return _top20_from_records(first), (access_token, first, cont, key)


def complete_us_trading_value_top100(top20, state):
    """Continue the same rank query, at most four more 20-row pages.

    Called only after the existing TOP20 file is committed. Credentials and
    continuation keys remain in memory and are never logged or persisted.
    """
    import time
    access_token, first, cont, key = state
    records = list(first)
    used = set()
    print("KIWOOM_US_TOP100_PAGE=1 ROWS=" + str(len(first)), flush=True)
    try:
        for page_number in range(2, 6):
            if len(records) >= 100 or cont.upper() != "Y":
                break
            if not key or len(key) > 50 or key in used:
                break
            used.add(key)
            time.sleep(0.4)
            # Four continuation requests are bounded to 4 seconds each.
            # The existing systemd service has a 50-second start timeout.
            page, cont, key = _fetch_rank_page(
                access_token, next_key=key, timeout=(1.5, 2.5))
            print("KIWOOM_US_TOP100_PAGE=" + str(page_number) +
                  " ROWS=" + str(len(page)), flush=True)
            if not page:
                break
            records.extend(page)
    except (KiwoomReadOnlyError, ValueError):
        print("KIWOOM_US_TOP100_CONTINUATION_FAILED", flush=True)
        return None
    top100 = _strict_top100(records)
    if top100 and [row["symbol"] for row in top100[:20]] != [row["symbol"] for row in top20]:
        top100 = None
    print("KIWOOM_US_TOP100_RECEIVED_ROWS=" + str(len(records)) +
          " VALID=" + ("yes" if top100 else "no"), flush=True)
    return top100


def fetch_us_trading_value_snapshot(*, token=None):
    """Convenience wrapper for callers that do not persist TOP20."""
    top20, state = fetch_us_trading_value_first(token=token)
    return top20, complete_us_trading_value_top100(top20, state)


# ---------- 미국주식 실시간 종목 조회 순위 (usa01980), read-only ----------
# Official example: Kiwoom-Securities/Kiwoom-REST-API examples/미국주식/순위정보/
# get_overseas_realtime_stock_view_rank.py. svc_type B286=30초, B281=1분, B282=10분, B283=1시간, B284=당일.
POPULAR_ID = "usa01980"
POPULAR_SVC_TYPES = {"B286", "B281", "B282", "B283", "B284"}


def parse_popular(records, limit):
    """[{rank, symbol, name, exchange}] in the provider's order; prices in the answer are ignored."""
    rows, seen = [], set()
    for record in records or []:
        if not isinstance(record, dict):
            continue
        code = str(record.get("stk_cd") or "").strip().upper()
        exchange = EXCHANGE_CODES.get(str(record.get("stex_tp") or "").strip().upper(),
                                      str(record.get("stex_tp") or "").strip().upper())
        name = str(record.get("stk_nm") or "").strip()
        if (not re.fullmatch(r"[A-Z0-9.\-]{1,20}", code) or exchange not in EXCHANGES
                or not name or len(name) > 80 or code in seen):
            continue
        seen.add(code)
        rows.append({"rank": len(rows) + 1, "symbol": code, "name": name, "exchange": exchange})
        if len(rows) >= limit:
            break
    return rows


def fetch_us_popular_top(limit=5, *, svc_type="B284", token=None, post=None):
    """US popular-stock ranking, first page only (one request). Never logs keys or the answer."""
    if type(limit) is not int or not 1 <= limit <= 20 or svc_type not in POPULAR_SVC_TYPES:
        raise ValueError("invalid_popular_request")
    headers = {"Content-Type": "application/json;charset=UTF-8",
               "authorization": "Bearer " + (token or issue_access_token()), "api-id": POPULAR_ID}
    try:
        response = (post or requests.post)(US_RANKING_PATH, json={"svc_type": svc_type}, headers=headers,
                                           timeout=10, allow_redirects=False)
        if response.status_code != 200:
            raise KiwoomReadOnlyError("kiwoom_popular_http_" + str(response.status_code))
        data = response.json()
    except (requests.RequestException, ValueError):
        raise KiwoomReadOnlyError("kiwoom_popular_transport_error") from None
    if not isinstance(data, dict):
        raise KiwoomReadOnlyError("kiwoom_popular_response_invalid")
    code = str(data.get("return_code", 0))
    if code not in ("0", "0000"):
        safe = code if re.fullmatch(r"-?[0-9]{1,6}", code) else "unknown"
        raise KiwoomReadOnlyError("kiwoom_popular_rejected_code_" + safe)
    records = data.get("result_list")
    if not isinstance(records, list):
        raise KiwoomReadOnlyError("kiwoom_popular_records_missing")
    print("KIWOOM_US_POPULAR_PAGE_ROWS=" + str(len(records)), flush=True)
    rows = parse_popular(records, limit)
    if not rows:
        raise KiwoomReadOnlyError("kiwoom_popular_records_empty")
    return rows
