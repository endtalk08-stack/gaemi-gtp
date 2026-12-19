"""자체 뉴스: 큰 옵션 거래 (template, no AI), during the US regular session.

Every 10 minutes while the New York market is open, for the server's current trading-value Top 20
(the Kiwoom usa20540 file that backend.kiwoom_us_value_collector refreshes every 5 minutes), find
option contracts whose volume so far today is at least 5 times the open interest before the session
and at least 5,000 contracts. Each contract gets one fact-only row ("…계약 거래됐다") the first time
it passes, once per day; the state file remembers it, so a rerun or a server restart never repeats it.
Calls and puts alike.

  * Option volume = each contract's dailyBar for today (Alpaca indicative feed, free plan, 15-minute
    delay), so a row reflects trading up to about 15 minutes earlier.
  * Open interest = Alpaca contracts API (paper host; the key is a paper key). It changes once a day,
    so it is read only for contracts that already have 5,000+ contracts today, and kept for the day.
    Only open interest dated before the session is used: the number the day's trading started from.
  * Contracts expiring today or on the next trading day are skipped (busy every day).

The data does not say who bought or sold, so the text only says a contract "traded". Amounts use the
indicative feed's VWAP and are approximate ("약 …달러").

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

# Owner 2026-12-19: "빼. 삭제" — option news is off. The timer may still fire; main() then makes no
# request and publishes nothing, and us_econ_calendar removes the rows already on the site.
# Set True to turn it back on.
OPTION_FLOW_ON = False

NEW_YORK = ZoneInfo("America/New_York")
STATE_PATH = Path("/var/lib/gaemigtp-news/us-option-flow-news-state.json")
TOP20_PATH = Path("/var/lib/gaemigtp-news/kiwoom-us-top20-news.json")
DATA = "https://data.alpaca.markets"
TRADING = "https://paper-api.alpaca.markets"

TOP_N = 20
MIN_MULTIPLE = 5          # volume so far today >= 5 x open interest
MIN_CONTRACTS = 5000      # and at least 5,000 contracts
MAX_ROWS = 40             # safety cap per day
WATCH_FROM = dt.time(9, 45)     # New York time: 09:30 open + the feed's 15-minute delay
WATCH_UNTIL = dt.time(16, 20)   # 16:00 close + delay, so the last trades are counted
TOP20_MAX_AGE = dt.timedelta(minutes=30)
CALL_GAP = 0.5            # seconds between Alpaca requests: at most 120 a minute
KEEP_DAYS = 3
CATEGORY = "수급"
ARTICLE_FORMAT = "option_flow"


# ---------- trading days ----------

def _is_trading_day(day):
    if day.weekday() >= 5:
        return False
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        return not _is_us_market_holiday(day)
    except Exception:
        return True


def next_trading_day(day):
    day += dt.timedelta(days=1)
    while not _is_trading_day(day):
        day += dt.timedelta(days=1)
    return day


def session_now(now):
    """Today's New York session date while it is being watched (09:45-16:20 New York), else None."""
    local = now.astimezone(NEW_YORK)
    if not _is_trading_day(local.date()) or not WATCH_FROM <= local.time() <= WATCH_UNTIL:
        return None
    return local.date()


# ---------- Korean text ----------

def _strike(value):
    return ("%.3f" % value).rstrip("0").rstrip(".")


def _month_day(day, base_year=None):
    text = "%d월 %d일" % (day.month, day.day)
    return text if base_year == day.year else "%d년 %s" % (day.year, text)


def amount_text(usd):
    """159,350,000 -> '약 1억 5,900만 달러'; 59,000,000 -> '약 5,900만 달러'; 3,400,000 -> '약 340만 달러'."""
    unit = 1_000_000 if usd >= 10_000_000 else 100_000
    man = int(round(usd / unit)) * unit // 10_000   # in 만
    eok, rest = divmod(man, 10_000)
    parts = []
    if eok:
        parts.append("%d억" % eok)
    if rest:
        parts.append("{:,}만".format(rest))
    return "약 " + " ".join(parts or ["0"]) + " 달러"


def build_row(hit, session, now):
    from backend.us_analyst_names import name_for
    name = name_for(hit["symbol"], hit["symbol"])
    right = "콜옵션" if hit["right"] == "C" else "풋옵션"
    multiple = int(round(hit["volume"] / hit["open_interest"]))
    expiry = dt.date.fromisoformat(hit["expiry"])
    title = (f"{name} {_month_day(expiry, session.year)} 만기, "
             f"행사가 {_strike(hit['strike'])}달러 {right}이 {hit['volume']:,}계약 거래됐다. "
             f"거래 전 미결제약정 {hit['open_interest']:,}계약의 약 {multiple}배이며, "
             f"지금까지 거래 금액은 {amount_text(hit['amount_usd'])}다.")
    return {
        "id": hashlib.sha1(("optionflow:%s:%s" % (session.isoformat(), hit["contract"])).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": CATEGORY, "title": title,
        "summary": "", "url": "", "published_at": now.isoformat(),
        "data_source": "Alpaca", "article_format": ARTICLE_FORMAT,
        "tickers": [hit["symbol"]], "issues": ["%s 미결제약정 약 %d배 거래" % (right, multiple)],
        "markets": [], "keyword": right + " 대량 거래",
        "option": {"trade_date": session.isoformat(), "contract": hit["contract"], "expiry": hit["expiry"],
                   "strike": hit["strike"], "right": hit["right"], "volume": hit["volume"],
                   "open_interest": hit["open_interest"], "open_interest_date": hit["open_interest_date"],
                   "amount_usd": round(hit["amount_usd"]), "as_of": now.isoformat()},
    }


# ---------- selection (pure) ----------

def parse_contract(osym):
    """'MSFT270219C00480000' -> ('MSFT', '2027-02-19', 'C', 480.0)."""
    root, tail = osym[:-15], osym[-15:]
    expiry = "20%s-%s-%s" % (tail[0:2], tail[2:4], tail[4:6])
    return root, expiry, tail[6], int(tail[7:]) / 1000


def select_hits(symbol, snapshots, open_interest, session):
    """Contracts of one underlying that pass the rule. open_interest: {osym: (value, date)}."""
    day = session.isoformat()
    skip_through = next_trading_day(session).isoformat()
    hits = []
    for osym, snap in (snapshots or {}).items():
        bar = (snap or {}).get("dailyBar") or {}
        if not str(bar.get("t", "")).startswith(day):
            continue
        try:
            root, expiry, right, strike = parse_contract(osym)
        except (ValueError, IndexError):
            continue
        if expiry <= skip_through or right not in ("C", "P"):
            continue
        volume = int(bar.get("v") or 0)
        oi, oi_date = open_interest.get(osym, (None, None))
        if not oi or oi <= 0 or not oi_date or str(oi_date) >= day:
            continue
        if volume < MIN_CONTRACTS or volume < MIN_MULTIPLE * oi:
            continue
        price = bar.get("vw") or bar.get("c") or 0
        hits.append({"symbol": symbol, "contract": osym, "expiry": expiry, "right": right,
                     "strike": strike, "volume": volume, "open_interest": int(oi),
                     "open_interest_date": str(oi_date), "amount_usd": float(volume) * float(price) * 100})
    return hits


def is_candidate(osym, snap, session):
    """A contract with 5,000+ contracts today that does not expire today or on the next trading day."""
    bar = (snap or {}).get("dailyBar") or {}
    if not str(bar.get("t", "")).startswith(session.isoformat()):
        return False
    try:
        _root, expiry, right, _strike = parse_contract(osym)
    except (ValueError, IndexError):
        return False
    return (right in ("C", "P") and expiry > next_trading_day(session).isoformat()
            and int(bar.get("v") or 0) >= MIN_CONTRACTS)


def read_top20(path, now):
    """The server's current trading-value Top 20 symbols in rank order, or (None, reason)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        captured = dt.datetime.fromisoformat(str(data.get("captured_at")).replace("Z", "+00:00"))
    except (OSError, ValueError, AttributeError):
        return None, "top20_unavailable"
    if now - captured > TOP20_MAX_AGE:
        return None, "top20_stale"
    rows = [r for r in data.get("items") or [] if isinstance(r, dict) and r.get("symbol")]
    symbols = [str(r["symbol"]).strip().upper() for r in sorted(rows, key=lambda r: r.get("rank") or 999)]
    return (symbols[:TOP_N], None) if symbols else (None, "top20_unavailable")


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

    def open_interest(self, symbol, from_day):
        out = {}
        for contracts in self.pages(TRADING + "/v2/options/contracts", {
                "underlying_symbols": symbol, "limit": 10000, "expiration_date_gte": from_day.isoformat()},
                "option_contracts"):
            for c in contracts:
                raw = c.get("open_interest")
                out[c.get("symbol")] = (float(raw) if raw not in (None, "") else None, c.get("open_interest_date"))
        return out

    def snapshots(self, symbol, from_day):
        out = {}
        for snaps in self.pages(DATA + "/v1beta1/options/snapshots/" + urllib.parse.quote(symbol), {
                "feed": "indicative", "limit": 1000, "expiration_date_gte": from_day.isoformat()}, "snapshots"):
            out.update(snaps)
        return out


def scan(session, client, symbols, oi_cache, fired):
    """New hits for these symbols. oi_cache {osym: [value, date]} is filled in place (open interest is
    read only for 5,000+ contracts not seen before today); fired holds contracts already published."""
    from_day = next_trading_day(session) + dt.timedelta(days=1)
    hits, errors = [], []
    for symbol in symbols:
        try:
            snaps = client.snapshots(symbol, from_day)
            candidates = {o: s for o, s in snaps.items() if o not in fired and is_candidate(o, s, session)}
            if any(o not in oi_cache for o in candidates):
                chain = client.open_interest(symbol, from_day)
                for osym in candidates:
                    oi_cache[osym] = list(chain.get(osym, (None, None)))
            oi = {o: tuple(oi_cache[o]) for o in candidates if o in oi_cache}
            hits += select_hits(symbol, candidates, oi, session)
        except RuntimeError as exc:
            errors.append("%s:%s" % (symbol, exc))
    hits.sort(key=lambda h: h["amount_usd"], reverse=True)
    return hits, errors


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


def run(now=None, *, state_path=STATE_PATH, top20_path=TOP20_PATH, client=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    session = session_now(now)
    if session is None:
        return {"status": "not_due"}
    state_path = Path(state_path)
    with open(str(state_path) + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy"}
        state = read_state(state_path)
        days = state.get("days") if isinstance(state.get("days"), dict) else {}
        record = days.get(session.isoformat()) or {}
        fired = set(record.get("fired") or [])
        oi_cache = record.get("oi") if isinstance(record.get("oi"), dict) else {}
        record["runs"] = int(record.get("runs", 0)) + 1
        symbols, problem = read_top20(top20_path, now)
        if symbols is None:
            record.update(last_run=now.isoformat(), errors=[problem], api_calls=0)
            days[session.isoformat()] = record
            state["days"] = days
            write_state(state, state_path)
            return {"status": "skipped", "session": session.isoformat(), "errors": [problem]}
        if len(fired) >= MAX_ROWS:
            return {"status": "full", "session": session.isoformat()}

        # One news item per stock per day: a stock already published today is not scanned again,
        # and within one run only its largest contract (hits come sorted by amount) is kept.
        done = set(record.get("stocks") or []) | {parse_contract(c)[0] for c in fired}
        client = client or Alpaca()
        hits, errors = scan(session, client, [s for s in symbols if s not in done], oi_cache, fired)
        picked = []
        for hit in hits:
            if hit["symbol"] not in done:
                done.add(hit["symbol"])
                picked.append(hit)
        new = [build_row(h, session, now) for h in picked[:MAX_ROWS - len(fired)]]
        fired.update(r["option"]["contract"] for r in new)
        cutoff = (session - dt.timedelta(days=KEEP_DAYS)).isoformat()
        kept = [r for r in state.get("rows") or [] if isinstance(r, dict)
                and str((r.get("option") or {}).get("trade_date", "")) >= cutoff]
        state["rows"] = kept + new
        record.update(fired=sorted(fired), stocks=sorted(done), oi=oi_cache, top20=symbols, last_run=now.isoformat(),
                      new_last=len(new), errors=errors[:20], api_calls=client.calls,
                      api_calls_total=int(record.get("api_calls_total", 0)) + client.calls)
        days[session.isoformat()] = record
        state["days"] = {k: v for k, v in days.items() if k >= cutoff}
        write_state(state, state_path)
        return {"status": "scanned", "session": session.isoformat(), "new": len(new),
                "published_today": len(fired), "errors": errors[:5], "api_calls": client.calls}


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
