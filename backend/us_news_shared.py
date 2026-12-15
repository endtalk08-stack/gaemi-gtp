"""Shared helpers for the US news jobs (market AI, sector news).

Moved unchanged from backend/us_news_ai_daily.py (the retired 120b stock AI, owner
2026-12-15) so that file can be removed. Behaviour is identical.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
NEWS_KEEP_HOURS = 24   # stored news articles are kept this long


def us_trading_day(now=None):
    """The New York trading date if a regular session is open today, else None."""
    now = now or dt.datetime.now(dt.timezone.utc)
    day = now.astimezone(NEW_YORK).date()
    if day.weekday() >= 5:
        return None
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        if _is_us_market_holiday(day):
            return None
    except Exception:
        pass
    return day


def published_at(article):
    raw = str(article.get("published_at") or article.get("pubDate") or "")
    try:
        stamp = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            stamp = parsedate_to_datetime(raw)
        except Exception:
            return None
    return stamp if stamp.tzinfo else None


def read_r2_json(object_key, uploader=None):
    """One JSON object from R2 (signed GET). Raises when it cannot be read."""
    import hashlib, hmac
    if uploader is None:
        from backend.services import r2_news_uploader as uploader
    now = dt.datetime.now(dt.timezone.utc)
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    empty = hashlib.sha256(b"").hexdigest()
    host = f"{uploader.ACCOUNT_ID}.r2.cloudflarestorage.com"
    uri = f"/{uploader.BUCKET}/{object_key}"
    headers = f"host:{host}\nx-amz-content-sha256:{empty}\nx-amz-date:{amz_date}\n"
    signed = "host;x-amz-content-sha256;x-amz-date"
    canonical = "\n".join(("GET", uri, "", headers, signed, empty))
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = uploader._sign(("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode(), day)
    for part in ("auto", "s3", "aws4_request"):
        key = uploader._sign(key, part)
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(uploader.ENDPOINT + uri, headers={
        "Authorization": f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, "
                         f"SignedHeaders={signed}, Signature={signature}",
        "x-amz-content-sha256": empty, "x-amz-date": amz_date})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read(3_000_000))


def upload_json(payload, object_key, uploader=None):
    if uploader is None:
        from backend.services.r2_news_uploader import upload_file as uploader
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
            path = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        if not uploader(path, object_key=object_key):
            raise RuntimeError("r2_upload_failed")
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def news_item(article, now):
    """The original worker's stored article shape, plus when it was first collected."""
    if not isinstance(article, dict):
        return None
    url = str(article.get("url") or article.get("originallink") or article.get("link") or "").strip()
    title = str(article.get("title") or "").strip()
    if not title or not url.startswith(("https://", "http://")):
        return None
    return {
        "title": title,
        "description": str(article.get("description") or ""),
        "url": url,
        "published_at": str(article.get("published_at") or article.get("pubDate") or ""),
        "source": str(article.get("source") or ""),
        "collected_at": now.isoformat(),
    }


def merge_news(previous, fresh, now, hours=NEWS_KEEP_HOURS):
    """New articles plus stored ones from the last `hours`; one copy per link, newest first."""
    merged, seen = [], set()
    first_seen = {}
    for item in previous or []:
        if isinstance(item, dict) and item.get("url") and item.get("collected_at"):
            first_seen.setdefault(item["url"], item["collected_at"])
    for item in list(fresh) + list(previous or []):
        if not isinstance(item, dict) or not item.get("url") or item["url"] in seen:
            continue
        item = {**item, "collected_at": first_seen.get(item["url"], item.get("collected_at") or now.isoformat())}
        stamp = published_at(item)
        if stamp is None:
            try:
                stamp = dt.datetime.fromisoformat(str(item["collected_at"]).replace("Z", "+00:00"))
            except ValueError:
                continue
        if not now - dt.timedelta(hours=hours) <= stamp <= now + dt.timedelta(minutes=5):
            continue
        seen.add(item["url"])
        merged.append((stamp, item))
    merged.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in merged]
