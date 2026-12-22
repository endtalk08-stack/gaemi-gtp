"""자체 뉴스: 장전 개미 인기종목 기술적 신호 (template, no AI), once a trading day.

At 09:00 New York (23:00 KST in winter, 30 minutes before the regular open), for the top 5 of
Kiwoom's US popular-stock ranking (usa01980, today), one row each:
  "장전 개미 인기종목 앤트로픽의 일봉 기술적 신호는 스트롱 바이다. 트레이딩뷰 자료에 따르면 바이 7개,
   뉴트럴 6개, 셀 0개다. RSI 78이고, 20일 이동평균선보다 36% 위에 있다. 종합 점수는 0.57이다."
  * Signal = TradingView daily technical rating Recommend.All (-1..1) in the words of its Korean screen:
    above 0.5 스트롱 바이, 0.1 and up 바이, above -0.1 뉴트럴, -0.5 and up 셀, else 스트롱 셀.
    The final sentence displays the same Recommend.All score to two decimal places.
  * 바이/뉴트럴/셀 counts = each indicator's vote by TradingView's rating rules, counted from the same
    answer (indicators with no value left out), as the 요약 row of its 테크니컬즈 screen shows.
  * Use the article issue as the only caption text after the stock name.
  * RSI, 20-day simple average and the close = the same daily indicator answer.
  * A missing RSI or 20-day average drops that clause. The pre-market price (quote rtc / rchp) is
    read but not written until the owner gives its wording.

Calls a day: Kiwoom 1 (+ token), TradingView 10 (quote and indicators per stock; the batch quote
is not on our plan). This job only writes its own state file; backend/us_econ_calendar.py (the
only writer of news/stocks/us/OWNNEWS.json) picks the rows up via rows_to_publish().
Key values are never printed.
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

# Switch (owner 2026-12-20). False: main() makes no request and publishes nothing.
TA_PREMARKET_ON = False  # Owner stopped popularity-based technical signal articles.

NEW_YORK = ZoneInfo("America/New_York")
STATE_PATH = Path("/var/lib/gaemigtp-news/us-ta-premarket-news-state.json")
TV_API = "https://api.tradingviewapi.com/api/"
SLOT = dt.time(9, 0)                      # New York
SLOT_WINDOW = dt.timedelta(minutes=12)    # the 5-minute timer lands inside this
TOP_N = 5
RELEASE_GAP = dt.timedelta(minutes=5)
REGULAR_OPEN = dt.time(9, 30)
CALL_GAP = 0.5
KEEP_DAYS = 3
CATEGORY = "기술적"
ARTICLE_FORMAT = "ta_premarket"
TV_EXCHANGES = {"ND": "NASDAQ", "NY": "NYSE", "NA": "AMEX"}


# ---------- trading day and slot ----------

def _is_trading_day(day):
    if day.weekday() >= 5:
        return False
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        return not _is_us_market_holiday(day)
    except Exception:
        return True


def due_day(now):
    """The New York date when now is inside today's 09:00 slot on a trading day, else None."""
    local = now.astimezone(NEW_YORK)
    if not _is_trading_day(local.date()):
        return None
    start = dt.datetime.combine(local.date(), SLOT, NEW_YORK)
    return local.date() if start <= local < start + SLOT_WINDOW else None


# ---------- which stocks (one place, so the source can change later) ----------

def pick_stocks():
    """Top 5 of Kiwoom's US popular ranking today: [{rank, symbol, name, exchange}]."""
    from backend.providers.kiwoom_us_rankings import fetch_us_popular_top
    return fetch_us_popular_top(TOP_N, svc_type="B284")


# ---------- text (pure) ----------

def signal(score):
    """TradingView's rating words as its Korean screen writes them (Recommend.All bands)."""
    if score > 0.5:
        return "스트롱 바이"
    if score >= 0.1:
        return "바이"
    if score > -0.1:
        return "뉴트럴"
    if score >= -0.5:
        return "셀"
    return "스트롱 셀"


def _num(v):
    return float(v) if type(v) in (int, float) and not isinstance(v, bool) else None


MA_KEYS = ["EMA10", "SMA10", "EMA20", "SMA20", "EMA30", "SMA30", "EMA50", "SMA50",
           "EMA100", "SMA100", "EMA200", "SMA200"]
GIVEN_MA = ["Rec.Ichimoku", "Rec.VWMA", "Rec.HullMA9"]
GIVEN_OSC = ["Rec.Stoch.RSI", "Rec.WR", "Rec.BBPower", "Rec.UO"]


def _side(buy, sell):
    return 1 if buy else -1 if sell else 0


def votes(ind):
    """(oscillator votes, moving-average votes): lists of 1 buy / 0 neutral / -1 sell, one per
    indicator that has a value, by TradingView's technical-rating rules. Indicators with no value
    are left out, as TradingView's screen does."""
    v = {k: _num(x) for k, x in ind.items()}
    close = v.get("close")
    ma = []
    for key in MA_KEYS:
        if v.get(key) is not None and close is not None:
            ma.append(_side(v[key] < close, v[key] > close))
    ma += [int(v[k]) for k in GIVEN_MA if v.get(k) is not None]
    osc = []
    rsi, rsi1 = v.get("RSI"), v.get("RSI[1]")
    if rsi is not None and rsi1 is not None:
        osc.append(_side(rsi < 30 and rsi > rsi1, rsi > 70 and rsi < rsi1))
    k, d = v.get("Stoch.K"), v.get("Stoch.D")
    if k is not None and d is not None:
        osc.append(_side(k < 20 and d < 20 and k > d, k > 80 and d > 80 and k < d))
    cci, cci1 = v.get("CCI20"), v.get("CCI20[1]")
    if cci is not None and cci1 is not None:
        osc.append(_side(cci < -100 and cci > cci1, cci > 100 and cci < cci1))
    adx, p, m, p1, m1 = (v.get(x) for x in ("ADX", "ADX+DI", "ADX-DI", "ADX+DI[1]", "ADX-DI[1]"))
    if None not in (adx, p, m, p1, m1):
        osc.append(_side(adx > 20 and p1 < m1 and p > m, adx > 20 and p1 > m1 and p < m))
    ao, ao1, ao2 = v.get("AO"), v.get("AO[1]"), v.get("AO[2]")
    if None not in (ao, ao1, ao2):
        buy = (ao > 0 and ao1 < 0) or (ao > 0 and ao1 > 0 and ao > ao1 and ao2 > ao1)
        sell = (ao < 0 and ao1 > 0) or (ao < 0 and ao1 < 0 and ao < ao1 and ao2 < ao1)
        osc.append(_side(buy, sell))
    mom, mom1 = v.get("Mom"), v.get("Mom[1]")
    if mom is not None and mom1 is not None:
        osc.append(_side(mom > mom1, mom < mom1))
    macd, sig = v.get("MACD.macd"), v.get("MACD.signal")
    if macd is not None and sig is not None:
        osc.append(_side(macd > sig, macd < sig))
    osc += [int(v[k]) for k in GIVEN_OSC if v.get(k) is not None]
    return osc, ma


def counts(ind):
    """{'buy', 'neutral', 'sell'} over oscillators and moving averages together (the 요약 row)."""
    osc, ma = votes(ind)
    every = osc + ma
    return {"buy": every.count(1), "neutral": every.count(0), "sell": every.count(-1)}


def _ida(word):
    """'스트롱 바이' -> '스트롱 바이다', '뉴트럴' -> '뉴트럴이다' (이다 after a final consonant)."""
    ch = word[-1]
    return word + ("이다" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "다")


def sentence(name, ind, quote=None):
    """None when there is no rating. The owner's fixed wording (2026-12-20 "이걸로 올려"); only the
    numbers change. The pre-market price clause waits for the owner's own wording (quote unused)."""
    score = _num(ind.get("Recommend.All"))
    if score is None:
        return None
    c = counts(ind)
    text = ("장전 개미 인기종목 %s의 일봉 기술적 신호는 %s. 트레이딩뷰 자료에 따르면 바이 %d개, 뉴트럴 %d개, 셀 %d개다."
            % (name, _ida(signal(score)), c["buy"], c["neutral"], c["sell"]))
    rsi, sma, close = _num(ind.get("RSI")), _num(ind.get("SMA20")), _num(ind.get("close"))
    sma_t = None
    if sma and close:
        gap = (close - sma) / sma * 100
        sma_t = "20일 이동평균선보다 %d%% %s에 있다" % (round(abs(gap)), "위" if gap >= 0 else "아래")
    if rsi is not None and sma_t:
        second = "RSI %d이고, %s" % (round(rsi), sma_t)
    elif rsi is not None:
        second = "RSI %d이다" % round(rsi)
    else:
        second = sma_t
    if second:
        text += " " + second + "."
    displayed_score = f"{score:.2f}"
    if displayed_score == "-0.00":
        displayed_score = "0.00"
    return text + f" 종합 점수는 {displayed_score}이다."


def build_row(stock, name, ind, quote, day, now):
    title = sentence(name, ind, quote)
    if not title:
        return None
    return {
        "id": hashlib.sha1(("tapremarket:%s:%s" % (day.isoformat(), stock["symbol"])).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": CATEGORY, "title": title,
        "summary": "", "url": "", "published_at": now.isoformat(),
        "data_source": "TradingView", "article_format": ARTICLE_FORMAT,
        "tickers": [stock["symbol"]], "issues": ["기술적 신호 " + signal(float(ind["Recommend.All"]))],
        "markets": [],
        "ta": {"trade_date": day.isoformat(), "popular_rank": stock["rank"], "score": ind.get("Recommend.All"),
               "rsi": ind.get("RSI"), "sma20": ind.get("SMA20"), "close": ind.get("close"),
               "premarket_price": quote.get("rtc"), "premarket_change_pct": quote.get("rchp")},
    }


# ---------- TradingView ----------

def _tv_key():
    # The key file the owner re-issues wins over an older value in the environment (same as
    # tv_news_collect.api_key); an older TRADINGVIEW_API_KEY elsewhere answers 403.
    from backend.tv_news_collect import api_key
    return api_key()


class TradingView:
    def __init__(self, opener=urllib.request.urlopen, sleep=time.sleep):
        self.key, self.opener, self.sleep, self.calls = _tv_key(), opener, sleep, 0

    def get(self, path):
        self.sleep(CALL_GAP)
        self.calls += 1
        req = urllib.request.Request(TV_API + path, headers={"Authorization": "Bearer " + self.key,
                                                             "User-Agent": "gaemiGTP-news/1.0"})
        try:
            with self.opener(req, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            raise RuntimeError("tv_http_%d" % exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise RuntimeError("tv_network") from None

    def quote(self, symbol):
        data = self.get("quote/" + urllib.parse.quote(symbol, safe=":"))
        q = ((data or {}).get("data") or {}).get("data") or {}
        return q if isinstance(q, dict) else {}

    def indicators(self, symbol):
        data = self.get("ta/" + urllib.parse.quote(symbol, safe=":") + "/indicators?interval=1D")
        d = (data or {}).get("data") or {}
        return d if isinstance(d, dict) else {}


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


def run(now=None, *, state_path=STATE_PATH, tv=None, stocks=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    day = due_day(now)
    if day is None:
        return {"status": "not_due"}
    state_path = Path(state_path)
    with open(str(state_path) + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy"}
        state = read_state(state_path)
        if day.isoformat() in (state.get("done") or []):
            return {"status": "done", "day": day.isoformat()}
        picked = stocks if stocks is not None else pick_stocks()
        tv = tv or TradingView()
        from backend.us_analyst_names import name_for
        new, errors = [], []
        for stock in picked:
            symbol = stock["symbol"]
            try:
                quote = tv.quote(symbol)
                full = str(quote.get("pro_name") or "") or "%s:%s" % (TV_EXCHANGES.get(stock.get("exchange"), "NASDAQ"), symbol)
                release_at = now + RELEASE_GAP * len(new)
                row = build_row(stock, name_for(symbol, stock.get("name") or symbol), tv.indicators(full), quote, day, release_at)
                if row:
                    new.append(row)
            except RuntimeError as exc:
                errors.append("%s:%s" % (symbol, exc))
        cutoff = (day - dt.timedelta(days=KEEP_DAYS)).isoformat()
        state["rows"] = [r for r in state.get("rows") or [] if isinstance(r, dict)
                         and str((r.get("ta") or {}).get("trade_date", "")) >= cutoff] + new
        state["done"] = sorted({d for d in state.get("done") or [] if d >= cutoff} | {day.isoformat()})
        state["last"] = {"at": now.isoformat(), "stocks": [s["symbol"] for s in picked], "new": len(new),
                         "errors": errors[:10], "tv_calls": tv.calls}
        write_state(state, state_path)
        return {"status": "published", "day": day.isoformat(), "new": len(new), "errors": errors[:5],
                "tv_calls": tv.calls}


def rows_to_publish(calendar_state, now, state_path=STATE_PATH):
    """Rows not yet handed to OWNNEWS. Called by backend/us_econ_calendar.py; file read only."""
    published = calendar_state.get("ta_premarket_published")
    published = published if isinstance(published, list) else []
    seen = set(published)
    local = now.astimezone(NEW_YORK)
    if not SLOT <= local.time() < REGULAR_OPEN:
        return []
    try:
        last = dt.datetime.fromisoformat(str(calendar_state.get("ta_premarket_last_release_at", "")))
        if last.tzinfo is not None and now - last < RELEASE_GAP:
            return []
    except ValueError:
        pass
    fresh = []
    for row in read_state(state_path).get("rows") or []:
        if not isinstance(row, dict) or row.get("id") in seen:
            continue
        try:
            stamp = dt.datetime.fromisoformat(str(row.get("published_at")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if stamp.tzinfo is None or stamp.astimezone(NEW_YORK).date() != local.date() or stamp > now:
            continue
        # One real publication per tick; after a delay do not dump several at once.
        fresh.append({**row, "published_at": now.isoformat()})
        published.append(row["id"])
        break
    if fresh:
        calendar_state["ta_premarket_published"] = published[-100:]
        calendar_state["ta_premarket_last_release_at"] = now.isoformat()
    return fresh


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    if not TA_PREMARKET_ON:
        return 0
    try:
        result = run()
    except Exception as exc:
        msg = str(exc)
        print("[us-ta-premarket] failed=" + (msg if msg.startswith(("kiwoom_", "tv_")) else type(exc).__name__),
              flush=True)
        return 1
    if result.get("status") != "not_due":
        print("[us-ta-premarket] " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
