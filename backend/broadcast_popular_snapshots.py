"""Broadcast-only Kiwoom snapshots. No HTTP server, news queue, or news DB."""
from datetime import datetime, timezone
import json
import os
import re
import time
from zoneinfo import ZoneInfo

import requests

from backend.providers.kiwoom_kr_popular import fetch_kr_popular
from backend.providers.kiwoom_us_quotes import KiwoomReadOnlyError, wait_for_us_read_slot
from backend.providers.kiwoom_us_rankings import EXCHANGES, EXCHANGE_CODES, US_RANKING_PATH

TOP_N = 10
INTERVAL_SECONDS = 60
US_RANK_TR = "usa01980"
KEYS = {"kr": "v1/kr.json", "us": "v1/us.json"}
MARKET_HOURS = {
    "kr": (ZoneInfo("Asia/Seoul"), 8, 20),
    "us": (ZoneInfo("America/New_York"), 4, 20),
}


def _num(value):
    s = str(value if value is not None else "").strip().replace(",", "")
    if not re.fullmatch(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,8})?", s):
        return None
    return float(s)


def fetch_us_popular_with_prices(token, *, post=None, now=None, pace=None):
    """One Kiwoom call for ranks and provider prices; no per-symbol fan-out."""
    (pace or wait_for_us_read_slot)()
    try:
        response = (post or requests.post)(
            US_RANKING_PATH,
            json={"svc_type": "B281"},  # recent 1 minute, not daily cumulative
            headers={"Content-Type": "application/json;charset=UTF-8",
                     "Authorization": "Bearer " + token, "api-id": US_RANK_TR},
            timeout=(2, 4), allow_redirects=False,
        )
        if response.status_code != 200:
            raise KiwoomReadOnlyError("us_popular_http_failure")
        doc = response.json()
    except (requests.RequestException, ValueError):
        raise KiwoomReadOnlyError("us_popular_transport_failure") from None
    if not isinstance(doc, dict) or str(doc.get("return_code")) not in {"0", "0000"}:
        raise KiwoomReadOnlyError("us_popular_request_rejected")
    records = doc.get("result_list")
    if not isinstance(records, list):
        raise KiwoomReadOnlyError("us_popular_result_missing")
    ranks, symbols, rows = set(), set(), []
    for raw in records:
        if not isinstance(raw, dict):
            continue
        rank = str(raw.get("rank", "")).strip()
        if not re.fullmatch(r"[0-9]{1,4}", rank):
            continue
        rank = int(rank)
        symbol = str(raw.get("stk_cd") or "").strip().upper()
        name = str(raw.get("stk_nm") or "").strip()
        provider_ex = str(raw.get("stex_tp") or "").strip().upper()
        exchange = EXCHANGE_CODES.get(provider_ex, provider_ex)
        if (not 1 <= rank <= TOP_N or rank in ranks or symbol in symbols or
                not re.fullmatch(r"[A-Z0-9.\-]{1,20}", symbol) or
                not name or len(name) > 80 or exchange not in EXCHANGES):
            continue
        ranks.add(rank)
        symbols.add(symbol)
        price = _num(raw.get("curr_pric"))
        rate = _num(raw.get("diff_rate_for_gjga"))
        sign = str(raw.get("sign_for_gjga") or "").strip()
        if rate is not None:
            if sign in {"4", "5", "-"}:
                rate = -abs(rate)
            elif sign in {"1", "2", "+"}:
                rate = abs(rate)
        rows.append({"rank": rank, "symbol": symbol, "name": name,
                     "exchange": exchange, "price": abs(price) if price else None,
                     "change_pct": rate, "quote_at": None})
    if not rows:
        raise KiwoomReadOnlyError("us_popular_empty_rank")
    return {"ok": True, "source": "kiwoom", "window": "1m", "currency": "USD",
            "captured_at": (now or datetime.now(timezone.utc)).isoformat(),
            "rank_as_of": None,  # Kiwoom does not label the rank timestamp time zone here.
            "change_basis": "kiwoom_reference",
            "items": sorted(rows, key=lambda row: row["rank"])}


def market_window(market, now):
    zone, start, end = MARKET_HOURS[market]
    local = now.astimezone(zone)
    return local.weekday() < 5 and start <= local.hour < end


def snapshot_once(now, get_token, publish, *, get_us=fetch_us_popular_with_prices,
                  get_kr=fetch_kr_popular, window=market_window):
    """Called by the service clock, never by a browser or a Pages GET."""
    wanted = [key for key in KEYS if window(key, now)]
    if not wanted:
        return {}
    token = get_token()
    results = {}
    for market in wanted:
        try:
            payload = get_us(token, now=now) if market == "us" else get_kr(token=token)
            if not payload["items"] or not 1 <= len(payload["items"]) <= TOP_N:
                raise ValueError("invalid_snapshot_count")
            payload = {**payload, "schema_version": 1, "market": market}
            publish(KEYS[market], payload)
            results[market] = True
        except (KiwoomReadOnlyError, ValueError, OSError) as exc:
            # Leave the last good snapshot in place; readers mark it aged.
            results[market] = False
            print("BCAST_POPULAR", market, type(exc).__name__, flush=True)
    return results


def _required_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError("missing_" + name)
    return value


def token_supplier():
    # Only explicitly provisioned broadcast credentials; no news credential fallback.
    key, secret = _required_env("BCAST_KIWOOM_APP_KEY"), _required_env("BCAST_KIWOOM_APP_SECRET")
    token, expires = None, 0.0

    def get():
        nonlocal token, expires
        if token and time.monotonic() < expires:
            return token
        try:
            res = requests.post("https://api.kiwoom.com/oauth2/token",
                                json={"grant_type": "client_credentials", "appkey": key, "secretkey": secret},
                                timeout=(2, 4), allow_redirects=False)
            doc = res.json() if res.status_code == 200 else {}
        except (requests.RequestException, ValueError):
            raise KiwoomReadOnlyError("broadcast_token_unavailable") from None
        token = doc.get("token") if isinstance(doc, dict) else None
        if not isinstance(token, str) or not token:
            raise KiwoomReadOnlyError("broadcast_token_unavailable")
        expires = time.monotonic() + 20 * 60
        return token

    return get


def private_r2_publisher():
    # Lazy dependency. Deployment must provide a dedicated, private bucket and
    # an R2 token scoped to it, never the existing NEWS_R2 bucket or token.
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError

    account = _required_env("BCAST_R2_ACCOUNT")
    bucket = _required_env("BCAST_R2_BUCKET")
    if not re.fullmatch(r"[a-f0-9]{32}", account) or not re.fullmatch(r"[a-z0-9-]+-broadcast-popular", bucket):
        raise RuntimeError("invalid_dedicated_broadcast_bucket")
    client = boto3.client("s3", endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
                          aws_access_key_id=_required_env("BCAST_R2_ACCESS_KEY_ID"),
                          aws_secret_access_key=_required_env("BCAST_R2_SECRET_ACCESS_KEY"),
                          region_name="auto",
                          config=Config(connect_timeout=2, read_timeout=4,
                                        retries={"total_max_attempts": 1}))

    def upload(key, payload):
        if key not in KEYS.values():
            raise ValueError("unexpected_broadcast_snapshot_key")
        wire = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        if not wire or len(wire) > 16_384:
            raise ValueError("invalid_broadcast_snapshot_size")
        try:
            client.put_object(Bucket=bucket, Key=key, Body=wire,
                              ContentType="application/json; charset=UTF-8", CacheControl="private, no-store")
        except (BotoCoreError, ClientError):
            raise OSError("broadcast_snapshot_upload_failed") from None
    return upload


def run():
    if os.environ.get("BCAST_POPULAR_COLLECTOR_ENABLED") != "1":
        raise SystemExit("broadcast_popular_disabled")
    get_token, publish = token_supplier(), private_r2_publisher()
    while True:
        start = time.monotonic()
        try:
            snapshot_once(datetime.now(timezone.utc), get_token, publish)
        except KiwoomReadOnlyError as exc:
            print("BCAST_POPULAR", type(exc).__name__, flush=True)
        time.sleep(max(1, INTERVAL_SECONDS - (time.monotonic() - start)))


if __name__ == "__main__":
    run()
