"""Toss-style "왜 올랐을까 / 왜 떨어졌을까" AI analysis for market assets (DigitalOcean).

Ten assets are planned (나스닥100, S&P500, 다우, 필라델피아 반도체, 비트코인, 금, WTI,
달러인덱스, 달러/원, 미국 10년물). This first version is a DRY RUN only:
it never publishes, it writes the inputs and the model answers to a local file so the owner
can judge the quality before anything reaches the site.

For each asset:

  quote (change %, from our quote sources; never from the model)
  + context: related assets' moves, US sector moves, today's US economic releases,
    the reasons already found by the stock AI for big movers
  + Naver news since the window start whose title names the asset (bodies read)
  -> one Groq request (same model and key as the stock AI and the US close summary)
  -> validate.

The title is built in code: "{cause}로 {asset} {pct}% {상승/하락}". The model writes only the
cause phrase (no numbers), one hashtag and three lines.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
MODEL = "openai/gpt-oss-120b"
QUOTE_API = "https://biquote.io/api/latest?"
INDUSTRY_URL = "https://127.0.0.1/market/us-industries?include=stocks"
ECON_STATE = Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
DRY_OUTPUT = Path("/var/lib/gaemigtp-news/us-market-ai-dry.json")
MAX_ARTICLES = 6
BODY_CHARS = 900
PACE_SECONDS = 75          # Groq free tier: 8,000 tokens a minute, shared with the stock AI
NO_NEWS_LINE = "뚜렷한 이유가 담긴 뉴스는 확인되지 않았어요."

# quote: biquote symbol. window_hours: how far back news may go.
ASSETS = {
    "nasdaq": {"name": "나스닥100", "quote": "USTEC", "window_hours": 14,
               "queries": ["뉴욕증시", "나스닥", "미국 증시 마감"],
               "terms": ["나스닥", "뉴욕증시", "뉴욕 증시", "미국 증시", "미 증시", "기술주", "빅테크"],
               "related": ["sp500", "dow", "us10y", "dxy"], "sectors": True},
    "sp500": {"name": "S&P500", "quote": "US500_X100", "window_hours": 14,
              "queries": ["뉴욕증시", "S&P500", "미국 증시 마감"],
              "terms": ["s&p", "뉴욕증시", "뉴욕 증시", "미국 증시", "미 증시"],
              "related": ["nasdaq", "dow", "us10y", "dxy"], "sectors": True},
    "dow": {"name": "다우", "quote": "US30_X10", "window_hours": 14,
            "queries": ["뉴욕증시", "다우지수"],
            "terms": ["다우", "뉴욕증시", "뉴욕 증시", "미국 증시", "미 증시"],
            "related": ["nasdaq", "sp500", "us10y"], "sectors": True},
    "gold": {"name": "금", "quote": "XAUUSD", "window_hours": 12,
             "queries": ["국제 금값", "금값", "금 가격"],
             "terms": ["금값", "금 가격", "국제 금", "금 선물", "금시세", "금 시세", "골드", "귀금속"],
             "related": ["dxy", "us10y", "usdkrw", "btc"], "sectors": False},
    "btc": {"name": "비트코인", "quote": "BTCUSD", "window_hours": 12,
            "queries": ["비트코인", "가상자산 시세"],
            "terms": ["비트코인", "btc", "가상자산", "암호화폐", "코인"],
            "related": ["nasdaq", "gold", "dxy", "us10y"], "sectors": False},
    "wti": {"name": "WTI", "quote": "USOIL", "window_hours": 12,
            "queries": ["국제유가", "WTI 유가"],
            "terms": ["유가", "wti", "원유", "브렌트", "opec"],
            "related": ["dxy", "nasdaq"], "sectors": False},
    "dxy": {"name": "달러인덱스", "quote": "DXY", "window_hours": 12,
            "queries": ["달러인덱스", "달러 강세", "달러 약세"],
            "terms": ["달러", "dxy"],
            "related": ["us10y", "usdkrw", "gold"], "sectors": False},
    "usdkrw": {"name": "달러/원 환율", "quote": "USDKRW", "window_hours": 12,
               "queries": ["원달러 환율", "환율 마감"],
               "terms": ["환율", "원·달러", "원달러", "원/달러", "달러"],
               "related": ["dxy", "us10y"], "sectors": False},
}


# ------------------------------------------------------------------ inputs --

def fetch_quotes(symbols, opener=urllib.request.urlopen):
    """{biquote symbol: {"price", "change_pct", "fresh"}} for the symbols that answered."""
    url = QUOTE_API + "&".join("symbols=" + urllib.parse.quote(s) for s in symbols)
    request = urllib.request.Request(url, headers={"User-Agent": "gaemiGTP-market-ai/1.0"})
    with opener(request, timeout=20) as response:
        data = json.load(response)
    out = {}
    for symbol in symbols:
        tick = data.get(symbol) if isinstance(data, dict) else None
        if not isinstance(tick, dict):
            continue
        price, change = tick.get("mid"), tick.get("dayDiffPercent")
        if type(price) not in (int, float) or type(change) not in (int, float):
            continue
        out[symbol] = {"price": price, "change_pct": round(float(change), 2),
                       "fresh": tick.get("stale") is not True and tick.get("marketState") != "closed",
                       "at": tick.get("timestamp")}
    return out


def read_sectors(opener=None):
    """US sector moves and the biggest movers per sector, from the local industry service."""
    try:
        opener = opener or urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        request = urllib.request.Request(INDUSTRY_URL, headers={"Origin": "https://gaemigtp-main.pages.dev"})
        with opener.open(request, timeout=30) as response:
            items = json.load(response).get("items") or []
    except Exception as exc:
        print("[market-ai] sectors_unavailable=" + type(exc).__name__, flush=True)
        return []
    rows = []
    for item in items:
        change = item.get("change_pct")
        if not isinstance(item, dict) or type(change) not in (int, float):
            continue
        stocks = [s for s in item.get("stocks") or [] if type(s.get("change_pct")) in (int, float)]
        stocks.sort(key=lambda s: abs(s["change_pct"]), reverse=True)
        rows.append({"name": item.get("name"), "change_pct": round(change, 2),
                     "movers": [(s.get("name"), round(s["change_pct"], 2)) for s in stocks[:3]]})
    rows.sort(key=lambda r: abs(r["change_pct"]), reverse=True)
    return rows


def read_econ_releases(now, path=ECON_STATE, hours=24):
    """US economic releases with an actual value in the last `hours` (from the 주요일정 job)."""
    try:
        items = json.loads(Path(path).read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for item in items:
        if not isinstance(item, dict) or item.get("kind") or not item.get("actual"):
            continue
        try:
            when = dt.datetime.fromisoformat(str(item.get("time")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.timedelta(0) <= now - when <= dt.timedelta(hours=hours):
            out.append(f"{item.get('title')}: 발표 {item.get('actual')}, 예상 {item.get('forecast') or '-'}, "
                       f"이전 {item.get('previous') or '-'}")
    return out[:12]


def read_stock_reasons(limit=8):
    """Big movers that the stock AI already explained today: (name, change, keyword)."""
    try:
        from backend.us_news_ai_daily import read_previous_items
        items = read_previous_items()
    except Exception:
        return []
    out = []
    for item in items:
        change = item.get("change_pct")
        keywords = item.get("keywords") or []
        if item.get("status") == "ok" and type(change) in (int, float) and keywords:
            out.append((item.get("name"), round(change, 2), keywords[0]))
    out.sort(key=lambda r: abs(r[1]), reverse=True)
    return out[:limit]


def _clean(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", str(value or "")))).strip()


def _published(raw):
    from email.utils import parsedate_to_datetime
    try:
        stamp = parsedate_to_datetime(str(raw or ""))
    except Exception:
        return None
    return stamp if stamp and stamp.tzinfo else None


def collect_articles(asset, now, *, search=None):
    """Newest articles in the window whose title names the asset, one per title."""
    if search is None:
        from backend.providers.naver_news import search_news as search
    since = now - dt.timedelta(hours=asset["window_hours"])
    terms = [t.lower() for t in asset["terms"]]
    seen, picked, fetched = set(), [], 0
    for query in asset["queries"]:
        rows = search(query, display=40, raise_on_error=False) or []
        fetched += len(rows)
        for row in rows:
            title = _clean(row.get("title"))
            url = str(row.get("originallink") or row.get("link") or "").strip()
            stamp = _published(row.get("pubDate"))
            key = re.sub(r"[^0-9a-z가-힣]", "", title.lower())[:30]
            if (not title or not url.startswith("http") or stamp is None or key in seen
                    or not since <= stamp <= now + dt.timedelta(minutes=5)):
                continue
            if not any(term in title.lower() for term in terms):
                continue
            seen.add(key)
            picked.append({"title": title, "url": url, "description": _clean(row.get("description")),
                           "_published": stamp})
    picked.sort(key=lambda a: a["_published"], reverse=True)
    return picked[:MAX_ARTICLES], fetched


def attach_bodies(articles, reader=None):
    if not articles:
        return articles
    try:
        if reader is None:
            from backend.services.news_detail import read_selected_article_details as reader
        details = reader([{"title": a["title"], "url": a["url"]} for a in articles],
                         limit=len(articles), with_sources=True)
        for article, detail in zip(articles, details or []):
            text = str((detail or {}).get("text") or "").strip() if isinstance(detail, dict) else ""
            if len(text) >= 300:
                article["body"] = text[:BODY_CHARS]
    except Exception as exc:
        print("[market-ai] body_error=" + type(exc).__name__, flush=True)
    return articles


# ------------------------------------------------------------------- model --

SYSTEM_PROMPT = """너는 미국 시장 뉴스를 한국 개인투자자에게 쉽게 설명하는 시황 분석가야.
주어진 시세 자료와 뉴스 기사만 근거로 오늘 이 자산이 왜 움직였는지 정리해.

규칙
1. 반드시 지정된 JSON 형식으로만 답해.
2. cause: 제목 앞부분에 들어갈 원인 구절. "~로" 앞에 붙는 명사구로, 숫자 없이 20자 안팎.
   예: "반도체주 전반 강세", "달러 강세 부담", "양자 보안 우려", "금리 인하 기대 후퇴"
   "상승", "하락", "급등" 같은 결과 표현은 쓰지 마.
3. hashtag: 원인을 나타내는 짧은 명사 1개. # 기호 없이. 예: "반도체강세", "달러강세", "금리인하기대"
4. lines는 정확히 3개, 각 1문장, 해요체, 70자 안팎.
   - lines[0]: 가장 직접적인 원인
   - lines[1]: 함께 움직인 업종·종목·자산이나 지표 (시세 자료에 있는 사실만)
   - lines[2]: 그 밖의 배경 (경제지표, 금리, 달러, 수급 등)
   종목과 업종 이름은 써도 되지만, 시세 자료나 기사에 없는 숫자는 쓰지 마.
5. 자료에 없는 이유를 지어내지 마. 근거가 약하면 confidence를 "low"로 해.
6. source_ids에는 근거로 쓴 기사 번호만 넣어."""

RESPONSE_SCHEMA = {
    "name": "market_move_analysis", "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False,
        "required": ["cause", "hashtag", "lines", "confidence", "source_ids"],
        "properties": {
            "cause": {"type": "string"}, "hashtag": {"type": "string"},
            "lines": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "string", "enum": ["high", "low"]},
            "source_ids": {"type": "array", "items": {"type": "integer"}},
        },
    },
}


def direction(change):
    return "상승" if change > 0 else "하락" if change < 0 else "보합"


def build_user_message(asset, quote, related, sectors, econ, stock_reasons, articles):
    lines = [f"자산: {asset['name']}", f"오늘 움직임: {quote['change_pct']:+.2f}% ({direction(quote['change_pct'])})", ""]
    if related:
        lines.append("함께 본 자산:")
        lines += [f"- {name}: {q['change_pct']:+.2f}%" for name, q in related]
        lines.append("")
    if sectors:
        lines.append("미국 업종 등락 (전 거래일 정규장):")
        for row in sectors[:8]:
            movers = ", ".join(f"{n} {c:+.2f}%" for n, c in row["movers"])
            lines.append(f"- {row['name']} {row['change_pct']:+.2f}% (크게 움직인 종목: {movers})")
        lines.append("")
    if stock_reasons:
        lines.append("종목 AI가 찾은 큰 움직임의 이유:")
        lines += [f"- {n} {c:+.2f}%: {k}" for n, c, k in stock_reasons]
        lines.append("")
    if econ:
        lines.append("최근 24시간 미국 경제지표:")
        lines += ["- " + e for e in econ]
        lines.append("")
    lines.append("기사:")
    for index, article in enumerate(articles, 1):
        stamp = article["_published"].astimezone(KST).strftime("%m-%d %H:%M")
        content = str(article.get("body") or article.get("description") or "")[:BODY_CHARS]
        lines.append(f"[{index}] ({stamp}) {article['title']} / {content}")
    return "\n".join(lines)


def call_groq(user_message, *, api_key=None, opener=urllib.request.urlopen, sleeper=time.sleep):
    api_key = api_key or os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("groq_key_missing")
    payload = {
        "model": MODEL, "temperature": 0.2, "max_completion_tokens": 1500, "reasoning_effort": "low",
        "response_format": {"type": "json_schema", "json_schema": RESPONSE_SCHEMA},
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": user_message}],
    }
    request = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json",
                 "User-Agent": "gaemiGTP-market-ai/1.0"}, method="POST")
    for attempt in range(2):
        try:
            with opener(request, timeout=60) as response:
                body = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                wait = float(exc.headers.get("retry-after") or 30) if exc.headers else 30
                sleeper(min(max(wait, 5), 90))
                continue
            raise RuntimeError("groq_http_" + str(exc.code)) from None
    choice = body["choices"][0]
    if choice.get("finish_reason") == "length":
        raise RuntimeError("groq_truncated")
    usage = body.get("usage") or {}
    return json.loads(choice["message"]["content"]), usage.get("total_tokens")


RESULT_WORD = re.compile(r"(상승|하락|급등|급락|폭등|폭락|반등)$")


def validate(result, article_count):
    problems = []
    if not isinstance(result, dict):
        return ["not_object"]
    cause = str(result.get("cause") or "").strip()
    if not cause or re.search(r"\d", cause) or RESULT_WORD.search(cause) or len(cause) > 30:
        problems.append("cause")
    tag = str(result.get("hashtag") or "").strip().lstrip("#")
    if not tag or len(tag) > 15 or " " in tag:
        problems.append("hashtag")
    lines = result.get("lines")
    if not isinstance(lines, list) or len(lines) != 3 or not all(isinstance(l, str) and l.strip() for l in lines):
        problems.append("lines")
    ids = result.get("source_ids") or []
    if any(type(i) is not int or not 1 <= i <= article_count for i in ids):
        problems.append("source_ids")
    return problems


def title(asset, quote, cause):
    cause = cause.strip()
    particle = "으로" if cause and (ord(cause[-1]) - 0xAC00) % 28 not in (0, 8) and "가" <= cause[-1] <= "힣" else "로"
    return f"{cause}{particle} {asset['name']} {abs(quote['change_pct']):.1f}% {direction(quote['change_pct'])}"


# --------------------------------------------------------------------- run --

def analyze(asset_id, *, now, quotes, sectors, econ, stock_reasons, groq=call_groq, search=None, reader=None):
    asset = ASSETS[asset_id]
    quote = quotes.get(asset["quote"])
    out = {"asset": asset_id, "name": asset["name"], "quote": quote}
    if not quote:
        return {**out, "status": "no_quote"}
    related = [(ASSETS[r]["name"], quotes[ASSETS[r]["quote"]]) for r in asset["related"]
               if r in ASSETS and ASSETS[r]["quote"] in quotes]
    articles, fetched = collect_articles(asset, now, search=search)
    articles = attach_bodies(articles, reader=reader)
    out["diagnostics"] = {"fetched": fetched, "articles": len(articles),
                          "bodies": sum(1 for a in articles if a.get("body"))}
    out["articles"] = [{"title": a["title"], "url": a["url"], "published_at": a["_published"].isoformat(),
                        "body": bool(a.get("body"))} for a in articles]
    if not articles:
        return {**out, "status": "no_news"}
    message = build_user_message(asset, quote, related, sectors if asset["sectors"] else [],
                                 econ, stock_reasons if asset["sectors"] else [], articles)
    out["user_message"] = message
    tokens = 0
    for attempt in range(2):
        result, used = groq(message)
        tokens += used or 0
        problems = validate(result, len(articles))
        if not problems:
            tag = str(result["hashtag"]).strip().lstrip("#")
            return {**out, "status": "ok", "tokens": tokens, "title": title(asset, quote, result["cause"]),
                    "hashtag": tag, "lines": [l.strip() for l in result["lines"]],
                    "confidence": result.get("confidence"), "source_ids": result.get("source_ids")}
        out.setdefault("problems", []).append(problems)
        message += ("\n\n응답 검증 오류: " + ", ".join(problems)
                    + "\n지정된 JSON 형식(cause 숫자 없음, hashtag 1개, lines 정확히 3개)에 맞춰 다시 작성해.")
    return {**out, "status": "invalid", "tokens": tokens}


def dry_run(asset_ids, *, now=None, output=DRY_OUTPUT, sleeper=time.sleep):
    now = now or dt.datetime.now(dt.timezone.utc)
    quotes = fetch_quotes(sorted({a["quote"] for a in ASSETS.values()}))
    sectors = read_sectors()
    econ = read_econ_releases(now)
    stock_reasons = read_stock_reasons()
    results = []
    for index, asset_id in enumerate(asset_ids):
        if index:
            sleeper(PACE_SECONDS)
        try:
            result = analyze(asset_id, now=now, quotes=quotes, sectors=sectors, econ=econ,
                             stock_reasons=stock_reasons)
        except Exception as exc:
            result = {"asset": asset_id, "status": "error", "error": type(exc).__name__ + ": " + str(exc)[:200]}
        print("[market-ai] %s status=%s" % (asset_id, result.get("status")), flush=True)
        results.append(result)
    payload = {"dry_run": True, "generated_at": now.isoformat(), "model": MODEL,
               "context": {"quotes": quotes, "sectors": sectors, "econ": econ, "stock_reasons": stock_reasons},
               "results": results}
    output = Path(output)
    fd, tmp = tempfile.mkstemp(dir=str(output.parent), prefix=".market-ai-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, output)
    return payload


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--dry" not in sys.argv[1:]:
        print("[market-ai] only --dry is supported in this version", flush=True)
        return 2
    asset_ids = [a for a in args if a in ASSETS] or ["nasdaq", "gold", "btc"]
    try:
        dry_run(asset_ids)
    except Exception as exc:
        print("[market-ai] failed=" + type(exc).__name__ + ": " + str(exc)[:200], flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
