"""자체 뉴스: 옵션 정보 (template, no AI), once an hour during the US regular session.

For a few representative stocks (SYMBOLS), every hour from 10:45 to 15:45 New York, one row:
  "옵션 정보입니다. 엔비디아는 현재 콜 72%, 풋 28%입니다. 한 시간 전보다 콜 쪽으로 3%포인트
   옮겨갔습니다. 가장 많이 거래된 옵션은 12월 24일 만기 행사가 190달러 콜로, 지금 주가 183.20달러보다
   3.7% 위입니다."
  * 콜/풋 = today's contract volume so far, all expiries (Alpaca indicative feed, free plan,
    15-minute delay), so the numbers reflect trading up to about 15 minutes earlier.
  * 한 시간 전 = the call share this job saved at the previous slot of the same day. The first slot
    of the day has no comparison sentence; a change under 2 points reads "한 시간 전과 비슷합니다".
  * 가장 많이 거래된 옵션 = the contract with the most volume today among expiries within 30 days
    and strikes within 20% of the latest IEX trade of the stock (far, long-dated hedges such as a
    -50% put block are left out; 2026-12-18 samples showed those otherwise come first).
  No time is written in the text (owner 2026-12-20: "시간 이런거 해줄필요 없어").

This job only writes its own state file. backend/us_econ_calendar.py (the only writer of
news/stocks/us/OWNNEWS.json) picks the rows up on its next minute run via rows_to_publish().
Alpaca GET requests only, at most 120 a minute (free plan limit 200). Key values are never printed.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

# Off until the owner has seen sample sentences (2026-12-20). The timer may still fire; main() then
# makes no request and publishes nothing, and us_econ_calendar removes option rows already on the site.
OPTION_FLOW_ON = False

NEW_YORK = ZoneInfo("America/New_York")
STATE_PATH = Path("/var/lib/gaemigtp-news/us-option-flow-news-state.json")
DATA = "https://data.alpaca.markets"

SYMBOLS = ["NVDA", "TSLA", "AAPL", "MSFT", "AMZN"]   # representative stocks, in this order
SLOTS = [dt.time(h, 45) for h in range(10, 16)]       # New York 10:45 ... 15:45
SLOT_WINDOW = dt.timedelta(minutes=12)                # the 10-minute timer lands inside this
NEAR_DAYS = 30            # "most traded" looks at expiries within this many days
PRICE_BAND = 0.20         # ... and strikes within 20% of the stock price (far hedges left out)
SAME_POINTS = 2           # a change under this many points reads "비슷합니다"
CALL_GAP = 0.5            # seconds between Alpaca requests: at most 120 a minute
KEEP_DAYS = 3
CATEGORY = "수급"
ARTICLE_FORMAT = "option_flow"


# ---------- trading days and slots ----------

def _is_trading_day(day):
    if day.weekday() >= 5:
        return False
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        return not _is_us_market_holiday(day)
    except Exception:
        return True


def due_slot(now):
    """(session date, slot 'HH:MM') when now is inside an hourly slot of a trading day, else None."""
    local = now.astimezone(NEW_YORK)
    if not _is_trading_day(local.date()):
        return None
    for slot in SLOTS:
        start = dt.datetime.combine(local.date(), slot, NEW_YORK)
        if start <= local < start + SLOT_WINDOW:
            return local.date(), slot.strftime("%H:%M")
    return None


# ---------- numbers (pure) ----------

def parse_contract(osym):
    """'MSFT270219C00480000' -> ('MSFT', '2027-02-19', 'C', 480.0)."""
    root, tail = osym[:-15], osym[-15:]
    expiry = "20%s-%s-%s" % (tail[0:2], tail[2:4], tail[4:6])
    return root, expiry, tail[6], int(tail[7:]) / 1000


def today_volumes(snapshots, session):
    """{contract: volume today} from option snapshots, contracts with no trade today left out."""
    out = {}
    for osym, snap in (snapshots or {}).items():
        bar = (snap or {}).get("dailyBar") or {}
        if not str(bar.get("t", "")).startswith(session.isoformat()):
            continue
        try:
            _root, _expiry, right, _strike = parse_contract(osym)
        except (ValueError, IndexError):
            continue
        volume = int(bar.get("v") or 0)
        if right in ("C", "P") and volume > 0:
            out[osym] = volume
    return out


def summarize(volumes, session, price=None):
    """{'call_pct', 'calls', 'puts', 'top': contract, 'top_volume'} or None when nothing traded.
    'top' is the most traded contract expiring within NEAR_DAYS with a strike within PRICE_BAND of
    the price (no price: no top)."""
    calls = sum(v for o, v in volumes.items() if parse_contract(o)[2] == "C")
    puts = sum(v for o, v in volumes.items() if parse_contract(o)[2] == "P")
    if calls + puts <= 0:
        return None
    last_day = (session + dt.timedelta(days=NEAR_DAYS)).isoformat()
    near = {o: v for o, v in volumes.items() if price and parse_contract(o)[1] <= last_day
            and abs(parse_contract(o)[3] - price) <= price * PRICE_BAND}
    top = max(near, key=lambda o: (near[o], o)) if near else None
    return {"call_pct": round(calls * 100 / (calls + puts)), "calls": calls, "puts": puts,
            "top": top, "top_volume": near.get(top, 0)}


# ---------- Korean text ----------

def _josa(word, with_batchim, without):
    ch = word[-1] if word else ""
    has = "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0
    return word + (with_batchim if has else without)


def _strike(value):
    return ("%.3f" % value).rstrip("0").rstrip(".")


def sentence(name, info, previous_pct, price):
    call = info["call_pct"]
    text = "옵션 정보입니다. %s 현재 콜 %d%%, 풋 %d%%입니다." % (_josa(name, "은", "는"), call, 100 - call)
    if previous_pct is not None:
        diff = call - previous_pct
        if diff >= SAME_POINTS:
            text += " 한 시간 전보다 콜 쪽으로 %d%%포인트 옮겨갔습니다." % diff
        elif -diff >= SAME_POINTS:
            text += " 한 시간 전보다 풋 쪽으로 %d%%포인트 옮겨갔습니다." % -diff
        else:
            text += " 한 시간 전과 비슷합니다."
    if info.get("top") and price:
        _root, expiry, right, strike = parse_contract(info["top"])
        day = dt.date.fromisoformat(expiry)
        gap = (strike - price) / price * 100
        side = "위" if gap >= 0 else "아래"
        kind = "콜로" if right == "C" else "풋으로"
        text += (" 가장 많이 거래된 옵션은 %d월 %d일 만기 행사가 %s달러 %s, 지금 주가 %s달러보다 %.1f%% %s입니다."
                 % (day.month, day.day, _strike(strike), kind, "%.2f" % price, abs(gap), side))
    return text


def build_row(symbol, info, previous_pct, price, session, slot, now):
    from backend.us_analyst_names import name_for
    name = name_for(symbol, symbol)
    return {
        "id": hashlib.sha1(("optioninfo:%s:%s:%s" % (session.isoformat(), slot, symbol)).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": CATEGORY, "title": sentence(name, info, previous_pct, price),
        "summary": "", "url": "", "published_at": now.isoformat(),
        "data_source": "Alpaca", "article_format": ARTICLE_FORMAT,
        "tickers": [symbol], "issues": ["옵션 콜 %d%%" % info["call_pct"]],
        "markets": [], "keyword": "옵션 정보",
        "option": {"trade_date": session.isoformat(), "slot": slot, "call_pct": info["call_pct"],
                   "calls": info["calls"], "puts": info["puts"], "previous_call_pct": previous_pct,
                   "top": info.get("top"), "top_volume": info.get("top_volume"), "price": price,
                   "as_of": now.isoformat()},
    }


# ---------- Alpaca ----------

def _first(*names):
    return next((os.environ[n] for n in names if os.environ.get(n)), None)


class Alpaca:
    def __init__(self, opener=urllib.request.urlopen, sleep=time.sleep):
        key = _first("APCA_API_KEY_ID", "ALPACA_API_KEY_ID", "ALPACA_API_KEY", "ALPACA_KEY_ID", "ALPACA_KEY")
        secret = _first("APCA_API_SECRET_KEY", "ALPACA_API_SECRET_KEY", "ALPACA_API_SECRET",
                        "ALPACA_SECRET_KEY", "ALPACA_SECRET")
        if not (key and secret):
            raise RuntimeError("alpaca_key_missing")
        self.headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "Accept": "application/json",
                        "User-Agent": "gaemiGTP-news/1.0"}
        self.opener, self.sleep, self.calls = opener, sleep, 0

    def get(self, url):
        for attempt in range(3):
            self.sleep(CALL_GAP)
            self.calls += 1
            try:
                with self.opener(urllib.request.Request(url, headers=self.headers), timeout=40) as response:
                    return json.loads(response.read().decode())
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt < 2:
                    self.sleep(min(int(exc.headers.get("retry-after") or 10), 30))
                    continue
                raise RuntimeError("alpaca_http_%d" % exc.code) from None
            except (urllib.error.URLError, TimeoutError, OSError):
                if attempt < 2:
                    self.sleep(3)
                    continue
                raise RuntimeError("alpaca_network") from None

    def pages(self, base, query, field):
        page = None
        while True:
            q = dict(query, **({"page_token": page} if page else {}))
            data = self.get(base + "?" + urllib.parse.urlencode(q))
            yield data.get(field) or ({} if field in ("bars", "snapshots") else [])
            page = data.get("next_page_token")
            if not page:
                return

    def snapshots(self, symbol, from_day):
        out = {}
        for snaps in self.pages(DATA + "/v1beta1/options/snapshots/" + urllib.parse.quote(symbol), {
                "feed": "indicative", "limit": 1000, "expiration_date_gte": from_day.isoformat()}, "snapshots"):
            out.update(snaps)
        return out

    def stock_price(self, symbol):
        data = self.get(DATA + "/v2/stocks/" + urllib.parse.quote(symbol) + "/snapshot?feed=iex")
        price = ((data or {}).get("latestTrade") or {}).get("p")
        return float(price) if type(price) in (int, float) and price > 0 else None


# ---------- state and hand-off ----------

def read_state(path=STATE_PATH):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def run(now=None, *, state_path=STATE_PATH, client=None, symbols=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    due = due_slot(now)
    if due is None:
        return {"status": "not_due"}
    session, slot = due
    state_path = Path(state_path)
    with open(str(state_path) + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy"}
        state = read_state(state_path)
        days = state.get("days") if isinstance(state.get("days"), dict) else {}
        record = days.get(session.isoformat()) or {}
        if slot in (record.get("slots") or []):
            return {"status": "done", "session": session.isoformat(), "slot": slot}
        last_pct = record.get("last_pct") if isinstance(record.get("last_pct"), dict) else {}
        client = client or Alpaca()
        new, errors = [], []
        for symbol in symbols or SYMBOLS:
            try:
                volumes = today_volumes(client.snapshots(symbol, session), session)
                if not volumes:
                    continue
                price = client.stock_price(symbol)
                info = summarize(volumes, session, price)
                if info is None:
                    continue
                new.append(build_row(symbol, info, last_pct.get(symbol), price, session, slot, now))
                last_pct[symbol] = info["call_pct"]
            except RuntimeError as exc:
                errors.append("%s:%s" % (symbol, exc))
        cutoff = (session - dt.timedelta(days=KEEP_DAYS)).isoformat()
        kept = [r for r in state.get("rows") or [] if isinstance(r, dict)
                and str((r.get("option") or {}).get("trade_date", "")) >= cutoff]
        state["rows"] = kept + new
        record.update(slots=sorted(set(record.get("slots") or []) | {slot}), last_pct=last_pct,
                      last_run=now.isoformat(), new_last=len(new), errors=errors[:20], api_calls=client.calls,
                      api_calls_total=int(record.get("api_calls_total", 0)) + client.calls)
        days[session.isoformat()] = record
        state["days"] = {k: v for k, v in days.items() if k >= cutoff}
        write_state(state, state_path)
        return {"status": "published", "session": session.isoformat(), "slot": slot, "new": len(new),
                "errors": errors[:5], "api_calls": client.calls}


def rows_to_publish(calendar_state, now, state_path=STATE_PATH):
    """Rows from this job not yet handed to OWNNEWS. Called by backend/us_econ_calendar.py;
    remembers what it handed over in the calendar's own state. Reads a file only, no request."""
    published = calendar_state.get("option_flow_published")
    published = published if isinstance(published, list) else []
    seen = set(published)
    fresh = []
    for row in read_state(state_path).get("rows") or []:
        if not isinstance(row, dict) or row.get("id") in seen:
            continue
        try:
            stamp = dt.datetime.fromisoformat(str(row.get("published_at")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if not now - dt.timedelta(hours=24) <= stamp <= now + dt.timedelta(minutes=5):
            continue
        fresh.append(row)
        published.append(row["id"])
    if fresh:
        calendar_state["option_flow_published"] = published[-300:]
    return fresh


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    if not OPTION_FLOW_ON:
        return 0
    try:
        result = run()
    except Exception as exc:
        print("[us-option-flow-news] failed=" + (str(exc) if str(exc).startswith("alpaca_") else type(exc).__name__),
              flush=True)
        return 1
    if result.get("status") != "not_due":
        print("[us-option-flow-news] " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
