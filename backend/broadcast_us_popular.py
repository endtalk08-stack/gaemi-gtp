"""US scheduled two-hour viewing popularity snapshots. Independent owner-only data, no AI or orders.

Kiwoom usa01980 B281 returns ranked stock/ETF identities, price and signed rate
in one response. Preserve the vendor's explicit ranking; never substitute turnover.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import math
import urllib.error
import os
import re
import time
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
NY = ZoneInfo("America/New_York")
OBJECT_KEY = "private/broadcast-popular/us.json"
API_ID = "usa01980"
FIELDS = ("rank", "stk_cd", "stk_nm", "sign", "chg_val", "curr_pric",
          "sign_for_gjga", "diff_rate_for_gjga", "sign_for_prev",
          "diff_rate_for_prev", "stex_tp")
DIRECTIONS = {"1": 1, "2": 1, "3": 0, "4": -1, "5": -1, "+": 1, "-": -1, "−": -1}

def market_open(now):
    local = now.astimezone(KST)
    if local.hour >= 20:
        return local.weekday() < 5
    if local.hour < 8:
        return (local.date() - dt.timedelta(days=1)).weekday() < 5
    return False

# The raw rank endpoint still returns a one-minute popularity window, but
# the caller requests exactly one snapshot per scheduled analysis slot.
ANALYSIS_SLOTS = ("10", "12", "14", "close")
EARLY_CLOSE_DAYS = {"2026-12-24", "2027-11-26", "2028-11-24"}

def analysis_slot(now):
    from backend.us_news_shared import us_trading_day
    if us_trading_day(now) is None:
        return None
    ny = now.astimezone(NY)
    close_hour = 13 if ny.date().isoformat() in EARLY_CLOSE_DAYS else 16
    if ny.hour == close_hour and 2 <= ny.minute <= 10:
        return "close"
    if ny.hour in (10, 12, 14) and ny.hour < close_hour and 0 <= ny.minute <= 10:
        return str(ny.hour)
    return None

def slot_identity(now):
    slot = analysis_slot(now)
    return (now.astimezone(NY).date().isoformat(), slot) if slot else None

def snapshot_matches_slot(data, identity):
    if not (identity is not None and isinstance(data, dict) and data.get("ok") is True
            and data.get("session_date") == identity[0] and data.get("analysis_slot") == identity[1]
            and data.get("market") == "us" and data.get("window") == "1m"):
        return False
    if identity[1] == "close":
        try:
            observed = dt.datetime.fromisoformat(data.get("rank_as_of", ""))
            if observed.tzinfo is None:
                return False
            ny = observed.astimezone(NY)
        except (TypeError, ValueError):
            return False
        hour = 13 if identity[0] in EARLY_CLOSE_DAYS else 16
        return ny.date().isoformat() == identity[0] and ny.hour == hour and ny.minute <= 10
    return True

def source_timestamp(data, now):
    date = re.sub(r"[-/]", "", str(data.get("base_date", "")).strip())
    clock = str(data.get("base_time", "")).strip().replace(":", "")
    if not re.fullmatch(r"\d{8}", date) or not re.fullmatch(r"\d{4}(?:\d{2})?", clock):
        raise ValueError("missing_rank_time")
    raw = dt.datetime.strptime(date + clock.ljust(6, "0"), "%Y%m%d%H%M%S")
    # The vendor may identify the market clock in New York or the Korean service clock.
    # Accept only a uniquely fresh timestamp; never substitute local receipt time.
    candidates = [raw.replace(tzinfo=zone).astimezone(KST) for zone in (KST, NY)]
    fresh = [at for at in candidates if -30 <= (now - at).total_seconds() <= 180]
    if len(fresh) != 1:
        raise ValueError("stale_rank_time")
    return fresh[0]

def number(value):
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).strip().replace(",", "").replace("−", "-")
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?%?", text):
        return None
    value = float(text.rstrip("%"))
    return value if math.isfinite(value) else None

def signed_rate(row):
    value = str(row.get("diff_rate_for_gjga", "")).strip().replace("−", "-")
    rate = number(value)
    if rate is None:
        return None
    direction = DIRECTIONS.get(str(row.get("sign_for_gjga", "")).strip())
    if direction is None:
        if rate == 0 or value.startswith(("+", "-")):
            return rate
        return None
    if (direction == 0 and rate != 0) or (rate < 0 and direction > 0) or (value.startswith("+") and direction < 0):
        return None
    return round(abs(rate) * direction, 8)

def record(raw):
    if isinstance(raw, (list, tuple)):
        return dict(zip(FIELDS, raw))
    return raw if isinstance(raw, dict) else {}

def position(raw):
    text = str(record(raw).get("rank", "")).strip()
    return int(text) if re.fullmatch(r"0*(?:[1-9]|1[0-9]|20)", text) else None

def snapshot(data, now):
    if str(data.get("return_code")) not in ("0", "0000") or not isinstance(data.get("result_list"), list):
        raise ValueError("rank_unavailable")
    observed = source_timestamp(data, now)
    rows = {}
    for raw in data["result_list"]:
        rank = position(raw)
        if rank is None:
            continue
        row = record(raw)
        name = str(row.get("stk_nm") or "").strip()
        symbol = str(row.get("stk_cd") or "").strip()
        exchange = str(row.get("stex_tp") or "").strip()
        if rank in rows or not name or len(name) > 80 or not re.fullmatch(r"[A-Za-z0-9.\-]{1,20}", symbol):
            raise ValueError("invalid_rank_identity")
        price = number(row.get("curr_pric"))
        rows[rank] = {"rank": rank, "name": name, "symbol": symbol,
                      "exchange": exchange[:16], "price": abs(price) if price not in (None,0) else None,
                      "change_pct": signed_rate(row), "quote_at": observed.isoformat()}
    if sorted(rows) != list(range(1, 21)):
        raise ValueError("incomplete_us_top20")
    return {"ok": True, "market": "us", "window": "1m", "rank_as_of": observed.isoformat(),
            "items": [rows[n] for n in range(1, 21)]}

AUTH_RECOVERY_CODES = frozenset({"8005", "8031", "8103"})
AUTH_RECOVERY_COOLDOWN_SECONDS = 300

def rejected_code(data):
    """Keep only a bounded numeric code, never log the vendor message."""
    code = str(data.get("return_code", "")).strip()
    detail = re.search(r"\[(\d{3,5}):|CODE=(\d{3,5})", str(data.get("return_msg", "")))
    if detail:
        code = detail.group(1) or detail.group(2)
    return code if re.fullmatch(r"-?\d{1,6}", code) else "unknown"

def should_recover_auth(reason, started, retry_after):
    if started < retry_after:
        return False
    # HTTP401 and known official expiry codes. On a generic 3 without a
    # detailed code, recover once with cooldown; do not loop on invalid keys.
    return reason == "us_popular_http_401" or reason in {
        "us_popular_rejected_" + code for code in AUTH_RECOVERY_CODES | {"3"}
    }

def fetch_page(token, cursor=""):
    import requests
    from backend.providers.kiwoom_us_quotes import wait_for_us_read_slot
    headers = {"authorization": "Bearer " + token, "api-id": API_ID,
               "Content-Type": "application/json;charset=UTF-8"}
    if cursor:
        headers.update({"cont-yn": "Y", "next-key": cursor})
    wait_for_us_read_slot()
    resp = requests.post("https://api.kiwoom.com/api/us/rkinfo", headers=headers,
                         json={"svc_type": "B281"}, timeout=6, allow_redirects=False)
    if resp.status_code != 200:
        raise RuntimeError("us_popular_http_" + str(resp.status_code))
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("rank_unavailable")
    code = str(data.get("return_code", ""))
    if code not in ("0", "0000"):
        raise RuntimeError("us_popular_rejected_" + rejected_code(data))
    key = resp.headers.get("next-key", "") if resp.headers.get("cont-yn", "").upper() == "Y" else ""
    return data, key

def fetch_rank(token, fetch=fetch_page):
    first, cursor = fetch(token)
    records = first.get("result_list")
    if not isinstance(records, list):
        raise ValueError("rank_unavailable")
    seen = {position(x) for x in records}
    if not set(range(1,21)) <= seen and cursor and len(cursor) <= 100:
        second, _ = fetch(token, cursor)
        if (str(second.get("return_code")) in ("0","0000") and
                isinstance(second.get("result_list"), list) and
                all(first.get(k) == second.get(k) for k in ("base_date", "base_time"))):
            first = {**first, "result_list": [*records, *second["result_list"]]}
    return first

def upload_snapshot(data, *, uploader=None, put=None):
    object_key = OBJECT_KEY
    if data.get("market") != "us" or data.get("ok") is not True or len(data.get("items", [])) != 20:
        raise ValueError("invalid_us_snapshot")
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
    if len(body) > 8192:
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


def main():
    from backend.providers.kiwoom_us_quotes import issue_access_token
    from backend.us_news_shared import read_r2_json
    token, token_until, last_slot, auth_retried_slot = None, 0, None, None
    while True:
        now = dt.datetime.now(KST)
        identity = slot_identity(now)
        if identity and identity != last_slot:
            # Set before the request. One bounded auth-recovery retry is allowed
            # within the same slot only, never another successful capture.
            last_slot = identity
            try:
                try:
                    prior = read_r2_json(OBJECT_KEY)
                except urllib.error.HTTPError as exc:
                    if exc.code != 404:
                        raise
                    prior = None
                if not snapshot_matches_slot(prior, identity):
                    started = time.monotonic()
                    if not token or started >= token_until:
                        token = issue_access_token()
                        token_until = started + 8 * 3600
                    raw = fetch_rank(token)
                    observed_now = dt.datetime.now(KST)
                    data = snapshot(raw, observed_now)
                    if slot_identity(observed_now) != identity:
                        raise ValueError("rank_finished_outside_slot")
                    data.update(session_date=identity[0], analysis_slot=identity[1])
                    if not snapshot_matches_slot(data, identity):
                        raise ValueError("ranking_wrong_analysis_slot")
                    upload_snapshot(data)
                    print("US_POPULAR_READY=" + json.dumps({"rank_as_of": data["rank_as_of"], "slot": identity[1], "rows": 20,
                        "valid_prices": sum(x["price"] is not None for x in data["items"]),
                        "valid_rates": sum(x["change_pct"] is not None for x in data["items"])}), flush=True)
            except Exception as exc:
                msg = str(exc)
                if not re.fullmatch(r"us_popular_(?:http|rejected)_[0-9a-z-]+|missing_rank_time|stale_rank_time|rank_unavailable|incomplete_us_top20|invalid_rank_identity|r2_http_\\d{3}|rank_finished_outside_slot|ranking_wrong_analysis_slot", msg):
                    msg = type(exc).__name__
                if should_recover_auth(msg, time.monotonic(), 0):
                    token = None
                    # 8005 was observed at the 2026-12-31 close. Invalidate the
                    # rejected token and permit one same-slot recovery request.
                    if auth_retried_slot != identity:
                        auth_retried_slot = identity
                        last_slot = None
                print("US_POPULAR_ERROR=" + json.dumps({"slot": identity[1], "reason": msg}), flush=True)
        # No provider or R2 polling outside the short analysis windows.
        time.sleep(30)

if __name__ == "__main__":
    main()
