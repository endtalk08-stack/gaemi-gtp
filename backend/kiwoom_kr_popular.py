"""Kiwoom 국내 실시간종목조회순위(ka00198) collector for the 개미인기종목 widget.

Ranks only: rank, code, name and the rank change. Kiwoom also returns past
prices and change rates in the same rows; they are dropped here on purpose.

Every minute it reads all five official windows once
(qry_tp 5=30초, 1=1분, 2=10분, 3=1시간, 4=당일 누적), keeps the top 20 of
each, writes one local file and copies it to R2 only when a list changed.
An empty or failed window keeps its last good list instead of erasing it.

Read-only public market TR; never touches account or order paths.
Credentials, tokens and response messages are never logged or stored.
"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import requests

API_URL = "https://api.kiwoom.com/api/dostk/stkinfo"
API_ID = "ka00198"
# Official ka00198 qry_tp values, in the order they are read.
WINDOWS = (("5", "30s"), ("1", "1m"), ("2", "10m"), ("3", "1h"), ("4", "today"))
LIMIT = 20
INTERVAL_SECONDS = 60
TOKEN_LIFETIME_SECONDS = 23 * 60 * 60
LOCAL_PATH = Path("/var/lib/gaemigtp-news/kiwoom-kr-popular.json")
OBJECT_KEY = "news/stocks/kr/POPULAR.json"

_CODE = re.compile(r"^[0-9A-Z]{6}(_[A-Z]{2})?$")
_RANK_CHANGE = re.compile(r"^[+-]?[0-9]{1,4}$")
_SIGN = re.compile(r"^[A-Z0-9+-]{0,2}$")
_DATE = re.compile(r"^[0-9]{8}$")
_TIME = re.compile(r"^[0-9]{6}$")


class KiwoomKrPopularError(RuntimeError):
    pass


def _text(value):
    return str(value if value is not None else "").strip()


def normalize_rows(records, limit=LIMIT):
    """Keep rank identity only. Unknown or malformed rows are skipped."""
    rows, seen = [], set()
    basis = None
    for record in records if isinstance(records, list) else []:
        if not isinstance(record, dict):
            continue
        code = _text(record.get("stk_cd")).upper()
        name = _text(record.get("stk_nm"))
        if not _CODE.match(code) or not name or len(name) > 40 or code in seen:
            continue
        try:
            rank = int(_text(record.get("bigd_rank")))
        except ValueError:
            continue
        if rank < 1:
            continue
        change = _text(record.get("rank_chg"))
        sign = _text(record.get("rank_chg_sign")).upper()
        day, clock = _text(record.get("dt")), _text(record.get("tm"))
        if basis is None and _DATE.match(day) and _TIME.match(clock):
            basis = day + clock
        seen.add(code)
        rows.append({
            "rank": rank,
            "code": code,
            "name": name,
            # Raw Kiwoom values; their meaning is confirmed from live data
            # before the widget draws any arrow.
            "rank_chg": int(change) if _RANK_CHANGE.match(change) else None,
            "rank_chg_sign": sign if _SIGN.match(sign) else "",
        })
    rows.sort(key=lambda row: row["rank"])
    return rows[:limit], basis


def fetch_window(token, qry_tp, *, post=requests.post):
    """One ka00198 page. Raises KiwoomKrPopularError with a safe code only."""
    try:
        response = post(
            API_URL, json={"qry_tp": qry_tp},
            headers={"Content-Type": "application/json;charset=UTF-8",
                     "authorization": "Bearer " + token, "api-id": API_ID},
            timeout=8, allow_redirects=False)
    except requests.RequestException:
        raise KiwoomKrPopularError("transport_error") from None
    if response.status_code != 200:
        raise KiwoomKrPopularError("http_" + str(int(response.status_code)))
    try:
        data = response.json()
    except ValueError:
        raise KiwoomKrPopularError("invalid_json") from None
    if not isinstance(data, dict):
        raise KiwoomKrPopularError("invalid_body")
    code = _text(data.get("return_code", 0))
    if code not in ("0", "0000"):
        safe = code if re.fullmatch(r"-?[0-9]{1,6}", code) else "unknown"
        raise KiwoomKrPopularError("rejected_code_" + safe)
    records = data.get("item_inq_rank")
    more = _text(response.headers.get("cont-yn")).upper() == "Y"
    return (records if isinstance(records, list) else []), more


class Collector:
    def __init__(self, *, issue_token=None, fetch=fetch_window, upload=None,
                 local_path=LOCAL_PATH, pause=time.sleep, wait_slot=None, clock=None):
        if issue_token is None:
            from backend.providers.kiwoom_us_quotes import issue_access_token as issue_token
        if wait_slot is None:
            from backend.providers.kiwoom_us_quotes import wait_for_us_read_slot as wait_slot
        self._issue_token = issue_token
        self._fetch = fetch
        self._upload = upload
        self._local_path = Path(local_path)
        self._pause = pause
        self._wait_slot = wait_slot
        self._clock = clock or time.monotonic
        self._token = None
        self._token_until = 0.0
        self.windows = {}
        self._published_signature = None

    def _token_value(self, renew=False):
        now = self._clock()
        if renew or not self._token or now >= self._token_until:
            self._token = self._issue_token()
            self._token_until = now + TOKEN_LIFETIME_SECONDS
        return self._token

    def read_all(self):
        """Read the five windows once. Returns how many came back non-empty."""
        filled = 0
        for index, (qry_tp, key) in enumerate(WINDOWS):
            if index:
                self._pause(0.4)
            self._wait_slot()
            try:
                try:
                    records, more = self._fetch(self._token_value(), qry_tp)
                except KiwoomKrPopularError as exc:
                    # One retry with a fresh token when Kiwoom refuses the old one;
                    # a rate-limit refusal (1700-1702) is not a token problem.
                    reason = str(exc)
                    if (not reason.startswith(("http_401", "rejected_code_"))
                            or reason.startswith("rejected_code_170")):
                        raise
                    self._wait_slot()
                    records, more = self._fetch(self._token_value(renew=True), qry_tp)
            except Exception as exc:
                print("[kr-popular] window=%s failed=%s" % (key, exc if isinstance(
                    exc, KiwoomKrPopularError) else type(exc).__name__), flush=True)
                continue
            rows, basis = normalize_rows(records)
            print("[kr-popular] window=%s received=%d kept=%d more=%s basis=%s" % (
                key, len(records), len(rows), "yes" if more else "no", basis or "-"), flush=True)
            if not rows:
                continue  # Keep the last good list for this window.
            filled += 1
            self.windows[key] = {"basis": basis, "items": rows}
        return filled

    def payload(self, now=None):
        now = now or dt.datetime.now(dt.timezone.utc)
        return {"schema_version": 1, "source": "kiwoom", "market": "KR",
                "rank_type": "realtime_lookup", "generated_at": now.isoformat(),
                "windows": {key: self.windows[key] for _, key in WINDOWS if key in self.windows}}

    def publish(self, now=None):
        if not self.windows:
            return "empty"
        data = self.payload(now)
        signature = json.dumps(data["windows"], ensure_ascii=False, sort_keys=True)
        if signature == self._published_signature:
            return "unchanged"
        write_local(data, self._local_path)
        upload = self._upload
        if upload is None:
            from backend.us_macro_news import upload_json as upload
        upload(data, OBJECT_KEY)
        self._published_signature = signature
        return "published"


def write_local(data, path):
    path = Path(path)
    if not path.parent.is_dir() or path.is_symlink():
        raise RuntimeError("unsafe_local_path")
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=str(path.parent),
                                         prefix=".kiwoom-kr-popular-", delete=False) as handle:
            temp_name = handle.name
            os.fchmod(handle.fileno(), 0o644)
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None and os.path.exists(temp_name):
            os.unlink(temp_name)


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    if len(sys.argv) > 1:
        raise SystemExit("unsupported_argument")
    collector = Collector()
    while True:
        started = time.monotonic()
        try:
            collector.read_all()
            print("[kr-popular] " + collector.publish(), flush=True)
        except Exception as exc:
            print("[kr-popular] cycle_failed=" + type(exc).__name__, flush=True)
        time.sleep(max(5.0, INTERVAL_SECONDS - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
