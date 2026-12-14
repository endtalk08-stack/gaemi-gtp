"""Hourly sector own news for the 업종 tab (no AI, fixed sentences).

Once an hour during the regular session (10:30, 11:30 ... 15:30 New York time)
the ten sector-map rows are ranked by the same ETF rates the sector map shows.
Each sector gets at most one keyword, by fixed number rules, in this order:

  업종 1위 / 업종 꼴찌        rank 1 / rank 10 of the ten rows
  순위 급상승 / 순위 급하락    3 or more places up / down since the last hour
  상승 전환 / 하락 전환        sign flipped since the last hour (both at least 0.1%)
  연속 강세 / 연속 약세        up / down at every hourly check today, from the 3rd check

One article per hour lists only the sectors with a keyword. The stock that led a
sector is its map stock with the largest move in the sector's direction.

Runs from the existing one-minute calendar job (backend/us_econ_calendar.py) and
calls the local sector API only when an hourly slot is due. Output: R2
news/stocks/us/SECTOROWN.json, with `items` (articles for the news widget) and
`sectors` (each sector's latest keyword, for the sector map to read later).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
STATE_PATH = Path("/var/lib/gaemigtp-news/us-sector-news-state.json")
OBJECT_KEY = "news/stocks/us/SECTOROWN.json"
INDUSTRY_URL = "https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap"
SLOT_HOURS = (10, 11, 12, 13, 14, 15)    # :30 past each hour, New York time
SLOT_MINUTE = 30
SLOT_WINDOW = dt.timedelta(minutes=20)   # retry every minute inside this window
KEEP = dt.timedelta(hours=24)
RANK_JUMP = 3
TURN_MIN = 0.1
STREAK_MIN = 3
MAX_LINES = 5
MIN_SECTORS = 8

# The sector map's ten rows, in its fixed order: key, name, ETF, source group, map stocks.
SECTORS = (
    ("theme_semiconductors", "반도체", "SOXX", "semiconductors",
     (("NVDA", "엔비디아"), ("MU", "마이크론"), ("SNDK", "샌디스크"), ("AMD", "AMD"),
      ("AVGO", "브로드컴"), ("INTC", "인텔"), ("TSM", "TSMC"), ("MRVL", "마벨 테크놀로지"),
      ("ASML", "ASML"), ("LRCX", "램 리서치"), ("AMAT", "어플라이드 머티어리얼즈"),
      ("SKHY", "SK하이닉스"))),
    ("information_technology", "정보기술", "XLK", "software",
     (("ANT", "앤트로픽"), ("AAPL", "애플"), ("MSFT", "마이크로소프트"),
      ("PANW", "팔로 알토 네트웍스"), ("CRWD", "크라우드스트라이크"), ("ORCL", "오라클"),
      ("CSCO", "시스코"), ("PLTR", "팔란티어"))),
    ("communication_services", "커뮤니케이션", "XLC", "communication",
     (("SPCX", "스페이스X"), ("META", "메타"), ("GOOGL", "알파벳"), ("APP", "앱러빈"))),
    ("consumer_discretionary", "경기소비재", "XLY", "consumer_discretionary",
     (("TSLA", "테슬라"), ("AMZN", "아마존"), ("HD", "홈 디포"), ("BKNG", "부킹 홀딩스"))),
    ("theme_bitcoin", "비트코인", "IBIT", "bitcoin_related",
     (("MSTR", "스트래티지"), ("COIN", "코인베이스"), ("HOOD", "로빈후드"), ("IREN", "아이렌"))),
    ("industrials", "산업재", "XLI", "industrials",
     (("BE", "블룸 에너지"), ("UBER", "우버"), ("CAT", "캐터필러"), ("VRT", "버티브"))),
    ("energy", "에너지", "XLE", "energy",
     (("GEV", "GE 버노바"), ("LNG", "셰니어 에너지"), ("XOM", "엑슨 모빌"), ("CVX", "셰브론"))),
    ("finance", "금융", "XLF", "finance",
     (("JPM", "JP모건"), ("V", "비자"), ("BRKB", "버크셔 해서웨이"), ("MA", "마스터카드"))),
    ("healthcare", "헬스케어", "XLV", "healthcare",
     (("LLY", "일라이 릴리"), ("GILD", "길리어드"), ("MRNA", "모더나"), ("UNH", "유나이티드헬스"))),
    ("consumer_staples", "필수소비재", "XLP", "consumer_staples",
     (("WMT", "월마트"), ("COST", "코스트코"), ("KO", "코카콜라"), ("PEP", "펩시코"))),
)
PRIORITY = ("top", "bottom", "jump_up", "jump_down", "turn_up", "turn_down", "streak_up", "streak_down")
KEYWORDS = {"top": "업종 1위", "bottom": "업종 꼴찌", "jump_up": "순위 급상승", "jump_down": "순위 급하락",
            "turn_up": "상승 전환", "turn_down": "하락 전환", "streak_up": "연속 강세", "streak_down": "연속 약세"}


def _number(value):
    return float(value) if type(value) in (int, float) and math.isfinite(value) else None


def _symbol(value):
    return str(value or "").strip().upper().split(".")[0].replace("-", "")


def _batchim(ch):
    code = ord(ch) - 0xAC00
    return 0 <= code <= 11171 and code % 28 != 0


def _particle(name, with_final, without_final):
    last = str(name).strip()[-1:]
    return with_final if last and (_batchim(last) or last in "013678LMNR") else without_final


def _pct(value):
    return ("+" if value > 0 else "") + ("%.1f" % value) + "%"


def _amount(value):
    return "%.1f%%" % abs(value)


def slot_for(now):
    """'10:30'... when an hourly slot is due at `now`, else None."""
    local = now.astimezone(NEW_YORK)
    for hour in SLOT_HOURS:
        start = local.replace(hour=hour, minute=SLOT_MINUTE, second=0, microsecond=0)
        if start <= local < start + SLOT_WINDOW:
            return "%02d:%02d" % (hour, SLOT_MINUTE)
    return None


def fetch_map(opener=None):
    import ssl
    import urllib.request
    request = urllib.request.Request(INDUSTRY_URL, headers={"Origin": "https://gaemigtp-main.pages.dev"})
    opener = opener or urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    with opener.open(request, timeout=30) as response:
        return json.load(response)


def read_rows(data):
    """Ten sector rows with the ETF rate (as on the sector map) and the map stocks' rates."""
    etf = {}
    for quote in (data or {}).get("etf_quotes") or []:
        if isinstance(quote, dict) and not quote.get("stale"):
            pct = _number(quote.get("change_pct"))
            if pct is not None:
                etf[_symbol(quote.get("symbol"))] = pct
    stocks = {}
    for group in (data or {}).get("items") or []:
        if not isinstance(group, dict):
            continue
        for stock in list(group.get("stocks") or []) + list(group.get("featured_stocks") or []):
            if not isinstance(stock, dict):
                continue
            pct = _number(stock.get("change_pct"))
            if pct is not None:
                stocks.setdefault(_symbol(stock.get("symbol")), pct)
    rows = []
    for key, name, ticker, _group, members in SECTORS:
        pct = etf.get(ticker)
        if pct is None:
            continue
        rows.append({"key": key, "name": name, "etf": ticker, "change_pct": round(pct, 2),
                     "stocks": [{"symbol": symbol, "name": label, "change_pct": round(stocks[symbol], 2)}
                                for symbol, label in members if symbol in stocks]})
    ranked = sorted(rows, key=lambda row: row["change_pct"], reverse=True)
    for rank, row in enumerate(ranked, 1):
        row["rank"] = rank
    return ranked


def keyword_for(row, total, previous, history):
    """The one keyword of a sector, or None. previous: last hour's {pct, rank}; history: today's rates."""
    pct, rank = row["change_pct"], row["rank"]
    found = set()
    if rank == 1:
        found.add("top")
    if rank == total:
        found.add("bottom")
    if previous:
        if previous["rank"] - rank >= RANK_JUMP:
            found.add("jump_up")
        if rank - previous["rank"] >= RANK_JUMP:
            found.add("jump_down")
        if previous["change_pct"] <= -TURN_MIN and pct >= TURN_MIN:
            found.add("turn_up")
        if previous["change_pct"] >= TURN_MIN and pct <= -TURN_MIN:
            found.add("turn_down")
    rates = history + [pct]
    if len(rates) >= STREAK_MIN and all(value > 0 for value in rates):
        found.add("streak_up")
    if len(rates) >= STREAK_MIN and all(value < 0 for value in rates):
        found.add("streak_down")
    return next((kind for kind in PRIORITY if kind in found), None)


def leader(row):
    """The map stock that moved most in the sector's direction."""
    pct = row["change_pct"]
    if abs(pct) < 0.005:
        return None
    sign = 1 if pct > 0 else -1
    movers = [stock for stock in row["stocks"] if stock["change_pct"] * sign > 0]
    return max(movers, key=lambda stock: stock["change_pct"] * sign) if movers else None


def sentence(row, kind, total, previous):
    name, pct = row["name"], row["change_pct"]
    move = _amount(pct) + " 올라" if pct > 0 else _amount(pct) + " 내려" if pct < 0 else "보합으로"
    if kind == "top":
        text = "%s 업종이 %s %d개 업종 중 1위다." % (name, move, total) if pct > 0 else \
            "%s 업종이 %s(%s) %d개 업종 중 가장 강했다." % (name, "보합" if pct == 0 else "내렸지만", _pct(pct), total)
    elif kind == "bottom":
        text = "%s 업종은 %s %d개 업종 중 꼴찌다." % (name, move, total) if pct < 0 else \
            "%s 업종은 %s %d개 업종 중 가장 약했다." % (name, move, total)
    elif kind in ("jump_up", "jump_down"):
        text = "%s 업종은 한 시간 전 %d위에서 %d위로 %s(%s)." % (
            name, previous["rank"], row["rank"], "올랐다" if kind == "jump_up" else "내려갔다", _pct(pct))
    elif kind in ("turn_up", "turn_down"):
        text = "%s 업종은 %s(%s)." % (
            name, "하락에서 상승으로 전환했다" if kind == "turn_up" else "상승에서 하락으로 전환했다", _pct(pct))
    else:
        text = "%s 업종은 장 시작 후 매시간 %s(%s)." % (
            name, "상승을 이어갔다" if kind == "streak_up" else "하락이 이어졌다", _pct(pct))
    lead = leader(row)
    if lead:
        text += " %s(%s)%s %s을 이끌었다." % (lead["name"], _pct(lead["change_pct"]),
                                          _particle(lead["name"], "이", "가"), "상승" if pct > 0 else "하락")
    return text


def headline(name, kind):
    return name + " " + KEYWORDS[kind]


def build(rows, snapshots):
    """Keywords for every sector and the article lines, from this hour's rows and today's earlier checks."""
    total = len(rows)
    last = snapshots[-1]["rows"] if snapshots else {}
    sectors, picked = [], []
    for row in rows:
        previous = last.get(row["key"])
        history = [snap["rows"][row["key"]]["change_pct"] for snap in snapshots if row["key"] in snap["rows"]]
        kind = keyword_for(row, total, previous, history)
        sectors.append({"key": row["key"], "name": row["name"], "etf": row["etf"],
                        "change_pct": row["change_pct"], "rank": row["rank"],
                        "keyword": headline(row["name"], kind) if kind else ""})
        if kind:
            picked.append((PRIORITY.index(kind), row["rank"], row, kind, previous))
    picked.sort(key=lambda entry: (entry[0], entry[1]))
    picked = picked[:MAX_LINES]
    # The best-ranked line leads; the weakest sector stays at the end.
    order = [entry for entry in picked if entry[3] != "bottom"] + [entry for entry in picked if entry[3] == "bottom"]
    lines = [sentence(row, kind, total, previous) for _p, _r, row, kind, previous in order]
    issues = [headline(row["name"], kind) for _p, _r, row, kind, _prev in order]
    return sectors, lines, issues


def read_state(path):
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(state, dict):
        raise ValueError("invalid_sector_state")
    return state


def write_state(state, path):
    import os
    import tempfile
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".sector-news-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(state, out, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def upload(payload):
    from backend.us_macro_news import upload_json
    upload_json(payload, OBJECT_KEY)


def _trading_day(now):
    from backend.us_news_ai_daily import us_trading_day
    return us_trading_day(now)


def run(now=None, *, state_path=STATE_PATH, fetcher=fetch_map, uploader=upload, trading_day=_trading_day):
    now = now or dt.datetime.now(dt.timezone.utc)
    slot = slot_for(now)
    if not slot:
        return {"status": "not_due"}
    if trading_day(now) is None:
        return {"status": "closed"}
    day = now.astimezone(NEW_YORK).date().isoformat()
    state = read_state(state_path)
    if state.get("day") != day:
        state = {"day": day, "snapshots": [], "items": state.get("items") or []}
    if any(snap.get("slot") == slot for snap in state["snapshots"]):
        return {"status": "not_due"}
    rows = read_rows(fetcher())
    if len(rows) < MIN_SECTORS:
        return {"status": "waiting_quotes", "sectors": len(rows)}
    sectors, lines, issues = build(rows, state["snapshots"])
    state["snapshots"].append({"slot": slot, "at": now.isoformat(),
                               "rows": {row["key"]: {"change_pct": row["change_pct"], "rank": row["rank"]}
                                        for row in rows}})
    body = " ".join(lines)
    item = {
        "id": hashlib.sha1(("sector:%s:%s" % (day, slot)).encode()).hexdigest()[:16],
        "source": "개미지티피", "category": "ETF", "article_format": "sector_hourly",
        "title": ", ".join(issues[:2]), "summary": body, "url": "", "published_at": now.isoformat(),
        "tickers": [], "markets": [], "issues": issues, "keyword": issues[0] if issues else "",
        "slot": slot,
    }
    cutoff = now - KEEP
    kept = [row for row in state["items"] if isinstance(row, dict) and row.get("id") != item["id"]
            and (_parse(row.get("published_at")) or cutoff) > cutoff]
    state["items"] = [item] + kept
    payload = {"ok": True, "generated_at": now.isoformat(), "items": state["items"],
               "sectors": {"day": day, "slot": slot, "at": now.isoformat(), "items": sectors}}
    uploader(payload)
    write_state(state, state_path)
    return {"status": "published", "slot": slot, "lines": len(lines)}


def _parse(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def main():
    try:
        print("[us-sector-news] " + json.dumps(run(), ensure_ascii=False), flush=True)
    except Exception as exc:
        print("[us-sector-news] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
