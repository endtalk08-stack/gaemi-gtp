"""Private Korean popularity snapshot. No orders, per-symbol quotes or public logs."""
from __future__ import annotations

import datetime as dt
import math
import re
import sys
import time
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
MAX_RANK = 20
RANK_PATTERN = r"0*(?:[1-9]|1[0-9]|20)"
OBJECT_KEY = "private/broadcast-popular/kr.json"
DIRECTIONS = {"1": 1, "2": 1, "3": 0, "4": -1, "5": -1, "+": 1, "-": -1, "−": -1}


def market_open(now):
    now = now.astimezone(KST)
    return now.weekday() < 5 and dt.time(9) <= now.time() < dt.time(15, 31)


def normalize_rate(row):
    value = str(row.get("base_comp_chgr", "")).strip().replace("−", "-")
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?%?", value):
        raise ValueError("bad_rate")
    rate = float(value.rstrip("%"))
    sign = DIRECTIONS.get(str(row.get("base_comp_sign", "")).strip())
    if (sign is None or not math.isfinite(rate) or (sign == 0 and rate != 0)
            or (rate < 0 and sign > 0) or (value.startswith("+") and sign < 0)):
        raise ValueError("bad_sign")
    return round(abs(rate) * sign, 8) if rate else 0.0


def rank_timestamp(row):
    date = re.sub(r"[-/]", "", str(row.get("dt", "")).strip())
    clock = str(row.get("tm", "")).strip().replace(":", "")
    if not re.fullmatch(r"\d{8}", date) or not re.fullmatch(r"\d{4}(?:\d{2})?", clock):
        raise ValueError("missing_rank_time")
    return dt.datetime.strptime(date + clock.ljust(6, "0"), "%Y%m%d%H%M%S").replace(tzinfo=KST)


def snapshot(data, now):
    if str(data.get("return_code")) not in ("0", "0000") or not isinstance(data.get("item_inq_rank"), list):
        raise ValueError("rank_unavailable")
    rows = {}
    stamps = []
    for row in data["item_inq_rank"]:
        rank = str(row.get("bigd_rank", "")).strip() if isinstance(row, dict) else ""
        if not re.fullmatch(RANK_PATTERN, rank):
            continue
        rank = int(rank)
        name = str(row.get("stk_nm") or "").strip()
        date = rank_timestamp(row)
        if rank in rows or not name or len(name) > 80 or not -30 <= (now - date).total_seconds() <= 180:
            raise ValueError("invalid_rank")
        rows[rank] = {"rank": rank, "name": name, "change_pct": normalize_rate(row)}
        stamps.append(date)
    if len(rows) < 10 or sorted(rows) != list(range(1, len(rows) + 1)):
        raise ValueError("incomplete_rank")
    return {"ok": True, "market": "kr", "window": "1m", "rank_as_of": min(stamps).isoformat(),
            "items": [rows[key] for key in sorted(rows)]}


def fetch_rank_page(token, cursor=""):
    import requests
    headers = {"authorization": "Bearer " + token, "api-id": "ka00198"}
    if cursor:
        headers.update({"cont-yn": "Y", "next-key": cursor})
    resp = requests.post("https://api.kiwoom.com/api/dostk/stkinfo",
        headers=headers, json={"qry_tp": "1"}, timeout=6, allow_redirects=False)
    if resp.status_code != 200:
        raise RuntimeError("rank_http_" + str(resp.status_code))
    next_key = resp.headers.get("next-key", "") if resp.headers.get("cont-yn") == "Y" else ""
    return resp.json(), next_key


def fetch_rank(token, fetch_page=fetch_rank_page):
    first, cursor = fetch_page(token)
    rows = first.get("item_inq_rank")
    if str(first.get("return_code")) not in ("0", "0000") or not isinstance(rows, list):
        return first
    ranks = {int(rank) for x in rows
             if isinstance(x, dict) and re.fullmatch(RANK_PATTERN, rank := str(x.get("bigd_rank", "")).strip())}
    if not all(rank in ranks for rank in range(1, MAX_RANK + 1)) and cursor:
        # One continuation only, and only when the first response lacks TOP 20.
        second, _ = fetch_page(token, cursor)
        records = second.get("item_inq_rank")
        if str(second.get("return_code")) in ("0", "0000") and isinstance(records, list):
            first = {**first, "item_inq_rank": [*rows, *records]}
    return first


def main(once=False):
    from backend.providers.kiwoom_us_quotes import issue_access_token
    from backend.us_news_shared import upload_json
    token = None
    token_until = 0
    last_stamp = None
    last_state = None
    while True:
        started = time.monotonic()
        now = dt.datetime.now(KST)
        if not market_open(now):
            token = None
            if once:
                print("KR_POPULAR_MARKET_CLOSED", flush=True)
                return 0
            time.sleep(30)
            continue
        try:
            if not token or started >= token_until:
                token = issue_access_token()
                token_until = started + 3600 * 8
            data = snapshot(fetch_rank(token), dt.datetime.now(KST))
            if data["rank_as_of"] != last_stamp:
                upload_json(data, OBJECT_KEY)
                last_stamp = data["rank_as_of"]
            state = "KR_POPULAR_READY rows=" + str(len(data["items"]))
        except Exception as exc:
            # Do not emit broker messages, credentials, names, or rates.
            state = "KR_POPULAR_NOT_READY " + (str(exc) if str(exc) in {
                "bad_rate", "bad_sign", "missing_rank_time", "invalid_rank", "rank_unavailable",
                "incomplete_rank", "r2_upload_failed", "rank_http_401", "rank_http_403"} else type(exc).__name__)
        if state != last_state or once:
            print(state, flush=True)
            last_state = state
        if once:
            return int(not state.startswith("KR_POPULAR_READY "))
        time.sleep(max(1, 60 - (time.monotonic() - started)))


if __name__ == "__main__":
    raise SystemExit(main("--once" in sys.argv[1:]))
