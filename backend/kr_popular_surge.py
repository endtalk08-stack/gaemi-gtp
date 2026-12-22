"""Price-triggered Korean popularity news. No AI or third-party articles."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import re
import time
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
PUBLIC_KEY = "news/stocks/kr/POPULARSURGE.json"
LEVELS = {"10": 1, "20": 2, "limit_up": 3}
KEYWORDS = {"10": "10% 급등", "20": "20% 급등", "limit_up": "상한가"}
MAX_ITEMS = 180
MAX_LOOKUPS = 4
TICKER = re.compile(r"[0-9A-Z]{6}")


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value))
        return parsed.astimezone(KST) if parsed.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def listing_day(value):
    value = str(value or "").strip()
    if re.fullmatch(r"\d{8}", value):
        try:
            return date(int(value[:4]), int(value[4:6]), int(value[6:]))
        except ValueError:
            pass
    return None


def price(value):
    value = str(value or "").strip().replace(",", "")
    if not re.fullmatch(r"[+-]?\d{1,12}", value):
        return None
    return abs(int(value)) or None


def reference_data(api_id, ticker, token):
    import requests
    if api_id not in {"ka10100", "ka10001"} or not TICKER.fullmatch(ticker):
        raise ValueError("invalid_surge_lookup")
    response = requests.post(
        "https://api.kiwoom.com/api/dostk/stkinfo",
        headers={"authorization": "Bearer " + token, "api-id": api_id},
        json={"stk_cd": ticker}, timeout=(2, 2), allow_redirects=False,
    )
    if response.status_code != 200:
        raise RuntimeError("surge_reference_http_" + str(response.status_code))
    data = response.json()
    if not isinstance(data, dict) or str(data.get("return_code")) not in {"0", "0000"}:
        raise ValueError("surge_reference_unavailable")
    return data


def stock_rank_candidates(raw, snapshot):
    """Match the verified snapshot's rank AND name; never guess a ticker."""
    by_rank = {}
    for row in raw.get("item_inq_rank", []):
        if not isinstance(row, dict):
            continue
        rank, ticker = str(row.get("bigd_rank", "")).strip(), str(row.get("stk_cd", "")).strip()
        if not re.fullmatch(r"0*(?:[1-9]|1[0-9]|20)", rank) or not TICKER.fullmatch(ticker):
            continue
        pos = int(rank)
        if pos in by_rank:
            by_rank[pos] = None
            continue
        by_rank[pos] = (ticker, str(row.get("stk_nm") or "").strip(), price(row.get("past_curr_prc")))
    for item in snapshot["items"]:
        values = by_rank.get(item["rank"])
        if values and values[1] == item["name"] and item["change_pct"] >= 10:
            yield item, values[0], values[2]


class SurgePublisher:
    def __init__(self, read, write, lookup=reference_data, sleep=time.sleep):
        self.read, self.write, self.lookup, self.sleep = read, write, lookup, sleep
        self.day, self.book = None, None
        self.listings, self.ceilings, self.retry_after = {}, {}, {}

    def _load(self, now):
        try:
            payload = self.read(PUBLIC_KEY)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            return []
        if not isinstance(payload, dict) or payload.get("ok") is not True or not isinstance(payload.get("items"), list):
            raise ValueError("surge_storage_shape")
        rows = []
        for row in payload["items"]:
            when = timestamp(row.get("published_at")) if isinstance(row, dict) else None
            if when is None or row.get("stage") not in LEVELS or not TICKER.fullmatch(str(row.get("ticker", ""))):
                raise ValueError("surge_storage_row")
            if now - timedelta(hours=24) <= when <= now + timedelta(seconds=30):
                rows.append(row)
        return rows

    def process(self, raw, snapshot, token, now=None):
        now = (now or datetime.now(KST)).astimezone(KST)
        mark = timestamp(snapshot.get("rank_as_of"))
        if (mark is None or mark.date() != now.date()
                or not -30 <= (now - mark).total_seconds() <= 180):
            return {"published": 0}
        day = now.date()
        if self.day != day:
            self.day, self.book = day, None
            self.listings.clear()
            self.ceilings.clear()
            self.retry_after.clear()
        candidates = list(stock_rank_candidates(raw, snapshot))
        if not candidates:
            return {"published": 0}
        if self.book is None:
            self.book = self._load(now)
        # Do not evict today's de-duplication history even on an unusually active day.
        old = [x for x in self.book if (timestamp(x["published_at"]) or now) >= now - timedelta(hours=24)]
        stages = {}
        for row in old:
            if timestamp(row["published_at"]).date() == day:
                ticker = row["ticker"]
                stages[ticker] = max(stages.get(ticker, 0), LEVELS[row["stage"]])
        added, calls, newly_listed, unknown, errors = [], 0, 0, 0, 0

        def get(api_id, ticker):
            nonlocal calls, errors
            key = (api_id, ticker)
            pause = self.retry_after.get(key)
            if calls >= MAX_LOOKUPS or (pause and now < pause):
                return None
            if calls:
                self.sleep(0.25)
            calls += 1
            try:
                return self.lookup(api_id, ticker, token)
            except Exception:
                errors += 1
                self.retry_after[key] = now + timedelta(minutes=3)
                return None

        for item, ticker, ranked_price in candidates:
            done = stages.get(ticker, 0)
            change = item["change_pct"]
            if done >= (3 if change >= 20 else 1) or len(old) + len(added) >= MAX_ITEMS:
                continue
            name = item["name"]
            if ticker not in self.listings:
                details = get("ka10100", ticker)
                if details:
                    first_day = listing_day(details.get("regDay"))
                    if (first_day and str(details.get("code") or "").strip() == ticker
                            and str(details.get("name") or "").strip() == name):
                        self.listings[ticker] = first_day
                    else:
                        self.retry_after[("ka10100", ticker)] = now + timedelta(minutes=3)
            first_day = self.listings.get(ticker)
            if first_day is None:
                unknown += 1
                continue
            if first_day >= day:
                newly_listed += 1
                continue

            stage = "20" if change >= 20 else "10"
            # Check the official ceiling; do not infer a limit-up just from percentage.
            if change >= 20:
                if not ranked_price:
                    continue
                if ticker not in self.ceilings:
                    quote = get("ka10001", ticker)
                    if quote:
                        ceiling = price(quote.get("upl_pric"))
                        if ceiling and str(quote.get("stk_cd") or "").strip() == ticker:
                            self.ceilings[ticker] = ceiling
                        else:
                            self.retry_after[("ka10001", ticker)] = now + timedelta(minutes=3)
                if ticker not in self.ceilings:
                    continue
                if self.ceilings[ticker] == ranked_price:
                    stage = "limit_up"
            if LEVELS[stage] <= done:
                continue

            move = f"{change:.2f}% 급등했다" if stage != "limit_up" else f"{change:.2f}% 올라 상한가에 닿았다"
            subject = name + ("이" if has_final_consonant(name) else "가")
            added.append({
                "id": f"kr-popular-surge-{day.isoformat()}-{ticker}-{stage}",
                "stock_name": name,
                "ticker": ticker,
                "rank": item["rank"],
                "stage": stage,
                "change_pct": change,
                "lines": [f"국내 인기순위 {item['rank']}위 {subject} 기준가 대비 {move}."],
                "keyword": name + " " + KEYWORDS[stage],
                "published_at": now.isoformat(timespec="seconds"),
                "rank_as_of": mark.isoformat(timespec="seconds"),
            })
            stages[ticker] = LEVELS[stage]
        if added:
            try:
                self.write({"ok": True, "items": added + old}, PUBLIC_KEY)
            except Exception:
                self.book = None  # Re-read if the write completed but the response was lost.
                raise
            self.book = added + old
        return {"published": len(added), "listings_excluded": newly_listed,
                "metadata_pending": unknown, "reference_errors": errors}


def has_final_consonant(name):
    return bool(name and "가" <= name[-1] <= "힣" and (ord(name[-1]) - ord("가")) % 28)


def make_publisher(write):
    from types import SimpleNamespace
    from backend.services import r2_news_uploader as uploader
    from backend.us_news_shared import read_r2_json

    account = str(uploader.ACCOUNT_ID)
    if not re.fullmatch(r"[a-f0-9]{32}", account) or uploader.BUCKET != "gaemigtp-news-data":
        raise ValueError("surge_storage_bucket")
    # Same account/host as the existing rank PUT, independent of any URL
    # overrides configured for separate news workers.
    client = SimpleNamespace(ACCOUNT_ID=account, BUCKET=uploader.BUCKET,
        ENDPOINT=f"https://{account}.r2.cloudflarestorage.com", _sign=uploader._sign)

    def read(key):
        if key != PUBLIC_KEY:
            raise ValueError("surge_storage_key")
        try:
            return read_r2_json(key, uploader=client)
        except HTTPError:
            raise
        except ValueError as exc:
            raise ValueError("surge_read_invalid") from exc

    return SurgePublisher(read, write)
