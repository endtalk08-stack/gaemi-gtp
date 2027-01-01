"""Private Korean popularity snapshot. No orders, per-symbol quotes or public logs."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import math
import os
import re
import sys
import time
from zoneinfo import ZoneInfo

from backend.providers.broadcast_etf_ranks import KR_HOLIDAYS

KST = ZoneInfo("Asia/Seoul")
MAX_RANK = 20
RANK_PATTERN = r"0*(?:[1-9]|1[0-9]|20)"
OBJECT_KEY = "private/broadcast-popular/kr.json"
AFTER_HOURS_KEY = "private/broadcast-popular/kr-after-hours.json"
SURGE_KEY = "news/stocks/kr/POPULARSURGE.json"
RANK_REAUTH_COOLDOWN_SECONDS = 300
DIRECTIONS = {"1": 1, "2": 1, "3": 0, "4": -1, "5": -1, "+": 1, "-": -1, "−": -1}


# KRX and NXT share these closed days; use the same calendar as the ETF feed.
def trading_day(now):
    local = now.astimezone(KST)
    return local.weekday() < 5 and local.date().isoformat() not in KR_HOLIDAYS


def session_open_time(now):
    # KRX first-session opening is delayed; NXT's premarket is not held.
    return dt.time(10) if now.astimezone(KST).date().isoformat() == "2027-01-04" else dt.time(8)


def market_open(now):
    now = now.astimezone(KST)
    return trading_day(now) and session_open_time(now) <= now.time() < dt.time(20, 1)


def regular_session(now):
    # Keep the existing regular-session closing snapshot and news schedule intact.
    now = now.astimezone(KST)
    return trading_day(now) and session_open_time(now) <= now.time() < dt.time(15, 31)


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


class RankUnavailable(ValueError):
    """Broker rank response failed; keep only sanitized numeric diagnostics."""
    def __init__(self, data):
        super().__init__("rank_unavailable")
        obj = data if isinstance(data, dict) else {}
        code = str(obj.get("return_code", ""))
        self.code = code if re.fullmatch(r"-?\d{1,6}", code) else "unknown"
        msg = str(obj.get("return_msg", ""))
        detail = re.search(r"\[(\d{3,5}):|CODE=(\d{3,5})", msg)
        self.detail_code = (detail.group(1) or detail.group(2)) if detail else None


def rank_needs_reauth(phase, exc, now, previous):
    # Do not retry or refresh tokens for malformed/stale rows, R2 failures,
    # or surge processing errors. Never issue a token on every failed poll.
    return (phase == "ranking" and
            (isinstance(exc, RankUnavailable) or str(exc) in ("rank_http_401", "rank_http_403")) and
            now - previous >= RANK_REAUTH_COOLDOWN_SECONDS)


def snapshot(data, now):
    if not market_open(now):
        raise ValueError("invalid_rank")
    if (not isinstance(data, dict) or str(data.get("return_code")) not in ("0", "0000")
            or not isinstance(data.get("item_inq_rank"), list)):
        raise RankUnavailable(data)
    rows = {}
    stamps = []
    for row in data["item_inq_rank"]:
        rank = str(row.get("bigd_rank", "")).strip() if isinstance(row, dict) else ""
        if not re.fullmatch(RANK_PATTERN, rank):
            continue
        rank = int(rank)
        name = str(row.get("stk_nm") or "").strip()
        date = rank_timestamp(row)
        if rank in rows or not name or len(name) > 80 or not market_open(date) or not -30 <= (now - date).total_seconds() <= 180:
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


def upload_private_rank(data, *, uploader=None, put=None):
    """Sign a PUT for the existing private rank object."""
    return _upload_popularity_object(data, OBJECT_KEY, uploader=uploader, put=put)


def upload_after_hours_rank(data, *, uploader=None, put=None):
    return _upload_popularity_object(data, AFTER_HOURS_KEY, uploader=uploader, put=put)


def upload_surge_articles(data, key):
    if key != SURGE_KEY or data.get("ok") is not True or not isinstance(data.get("items"), list):
        raise ValueError("unexpected_surge_destination")
    return _upload_popularity_object(data, SURGE_KEY)


def _upload_popularity_object(data, object_key, *, uploader=None, put=None):
    if object_key not in {OBJECT_KEY, AFTER_HOURS_KEY, SURGE_KEY}:
        raise ValueError("unexpected_r2_destination")
    if uploader is None:
        from backend.services import r2_news_uploader as uploader
    if put is None:
        import requests
        put = requests.put
    account = str(uploader.ACCOUNT_ID)
    if not re.fullmatch(r"[a-f0-9]{32}", account) or uploader.BUCKET != "gaemigtp-news-data":
        raise ValueError("unexpected_r2_destination")
    access = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
    secret = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
    if not access or not secret:
        raise ValueError("missing_r2_credentials")
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(body) > (8192 if object_key in {OBJECT_KEY, AFTER_HOURS_KEY} else 131072):
        raise ValueError("rank_payload_size")
    digest = hashlib.sha256(body).hexdigest()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    day = stamp[:8]
    host = f"{account}.r2.cloudflarestorage.com"
    uri = f"/{uploader.BUCKET}/{object_key}"
    headers = {"content-type": "application/json", "host": host,
               "x-amz-content-sha256": digest, "x-amz-date": stamp}
    signed_headers = ";".join(headers)
    header_lines = "".join(f"{k}:{v}\n" for k, v in headers.items())
    canonical = "\n".join(("PUT", uri, "", header_lines, signed_headers, digest))
    scope = f"{day}/auto/s3/aws4_request"
    message = "\n".join(("AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    signing_key = ("AWS4" + secret).encode()
    for component in (day, "auto", "s3", "aws4_request"):
        signing_key = uploader._sign(signing_key, component)
    sig = hmac.new(signing_key, message.encode(), hashlib.sha256).hexdigest()
    headers["Authorization"] = f"AWS4-HMAC-SHA256 Credential={access}/{scope}, SignedHeaders={signed_headers}, Signature={sig}"
    res = put("https://" + host + uri, data=body, headers=headers, timeout=10, allow_redirects=False)
    if not 200 <= res.status_code < 300:
        raise RuntimeError("r2_http_" + str(res.status_code))


def main(once=False):
    from backend.providers.kiwoom_us_quotes import issue_access_token
    # The once check never publishes an article. In live mode, keep the side job
    # off the ranking loop and do not queue it if its previous tick is still busy.
    publisher, worker, in_flight = None, None, None
    last_surge_state = None
    if not once and os.environ.get('KR_POPULAR_SURGE_ENABLED', 'true') == 'true':
        try:
            from concurrent.futures import ThreadPoolExecutor
            from backend.kr_popular_surge import make_publisher
            publisher = make_publisher(upload_surge_articles)
            worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kr-surge")
        except Exception as exc:
            print("KR_POPULAR_SURGE_INIT=" + type(exc).__name__, flush=True)
    token = None
    token_until = 0
    last_rank_reauth = float("-inf")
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
        phase = 'authorization'
        try:
            if not token or started >= token_until:
                token = issue_access_token()
                token_until = started + 3600 * 8
            phase = 'ranking'
            raw = fetch_rank(token)
            data = snapshot(raw, dt.datetime.now(KST))
            phase = 'storage'
            if data["rank_as_of"] != last_stamp:
                # Retain kr.json at 15:30 for existing closing analysis consumers.
                if regular_session(dt.datetime.fromisoformat(data["rank_as_of"])):
                    upload_private_rank(data)
                else:
                    upload_after_hours_rank(data)
                last_stamp = data["rank_as_of"]
                if worker is not None and (in_flight is None or in_flight.done()):
                    if in_flight is not None:
                        try:
                            result = in_flight.result()
                            key = (result.get("metadata_pending", 0), result.get("reference_errors", 0))
                            if result["published"] or key != last_surge_state:
                                print("KR_POPULAR_SURGE=" + json.dumps(result), flush=True)
                                last_surge_state = key
                        except Exception as exc:
                            problem = str(exc)
                            if not re.fullmatch(r"surge_(?:read|write|storage)_[a-z_]+|r2_http_\d{3}", problem):
                                problem = type(exc).__name__
                            print("KR_POPULAR_SURGE_ERROR=" + problem, flush=True)
                    in_flight = worker.submit(publisher.process, raw, data, token)
            state = "KR_POPULAR_READY rows=" + str(len(data["items"]))
        except Exception as exc:
            if rank_needs_reauth(phase, exc, started, last_rank_reauth):
                # Force a fresh token on the next regular minute poll,
                # without increasing the rank request rate.
                token = None
                last_rank_reauth = started
                print("KR_POPULAR_REAUTH_SCHEDULED", flush=True)
            # Do not emit broker messages, credentials, names, or rates.
            state = "KR_POPULAR_NOT_READY " + phase + " " + (str(exc) if re.fullmatch(r"r2_http_\d{3}", str(exc)) or str(exc) in {
                "bad_rate", "bad_sign", "missing_rank_time", "invalid_rank", "rank_unavailable",
                "incomplete_rank", "unexpected_r2_destination", "missing_r2_credentials", "rank_payload_size", "rank_http_401", "rank_http_403"} else type(exc).__name__)
            if isinstance(exc, RankUnavailable):
                state += " code=" + exc.code
                if exc.detail_code:
                    state += " detail_code=" + exc.detail_code
        if state != last_state or once:
            print(state, flush=True)
            last_state = state
        if once:
            return int(not state.startswith("KR_POPULAR_READY "))
        time.sleep(max(1, 60 - (time.monotonic() - started)))


if __name__ == "__main__":
    raise SystemExit(main("--once" in sys.argv[1:]))
