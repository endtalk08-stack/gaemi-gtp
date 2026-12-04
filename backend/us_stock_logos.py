"""TradingView logo ids for US stocks (industry map), looked up once and reused.

  industry map stocks -> tickers without a saved logo id -> TradingView quote (logoid)
  -> local state file -> R2 news/ai/us/LOGOS.json {SYMBOL: logoid}

The browser draws https://s3-symbol-logo.tradingview.com/{logoid}.svg. A ticker is
asked once; a ticker TradingView has no logo for is remembered as "" and not asked again.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import ssl
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

STATE_PATH = Path("/var/lib/gaemigtp-news/us-stock-logos.json")
TOP100_FILE = Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json")
# Shown by the industry map in addition to the server's stocks (market-sidebar.js featuredSymbols).
FEATURED = ("NVDA", "TSM", "AVGO", "AMD", "MU", "SKHY", "ANT", "MSFT", "AAPL", "PLTR", "ORCL", "CRM")
OBJECT_KEY = "news/ai/us/LOGOS.json"
SYMBOL = re.compile(r"[A-Z][A-Z0-9.-]{0,14}\Z")
LOGOID = re.compile(r"[a-z0-9][a-z0-9/-]{0,80}\Z")
PACE_SECONDS = 1.0
INDUSTRY_URL = "https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap"
TV_API = "https://api.tradingviewapi.com/api/"
TV_KEY_PATH = Path("/var/lib/gaemigtp-news/tradingview.env")


def tv_key():
    try:
        for line in TV_KEY_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("TRADINGVIEW_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return os.environ.get("TRADINGVIEW_API_KEY", "").strip()


def tv_get(path, *, key=None, opener=urllib.request.urlopen):
    key = key or tv_key()
    if not key:
        raise RuntimeError("tradingview_key_missing")
    request = urllib.request.Request(TV_API + path, headers={
        "Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-logos/1.0"})
    with opener(request, timeout=30) as response:
        return json.load(response)


def read_state(path=STATE_PATH):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {k: v for k, v in (data.get("items") or {}).items() if SYMBOL.match(k) and isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def write_state(items, path=STATE_PATH):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".logos-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"items": items}, handle, ensure_ascii=False, sort_keys=True)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def industry_symbols(opener=None):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    request = urllib.request.Request(INDUSTRY_URL, headers={"Host": "quotes.gaemigtp.com",
                                                            "User-Agent": "gaemiGTP-logos/1.0"})
    if opener is None:
        response = urllib.request.urlopen(request, timeout=20, context=ctx)
    else:
        response = opener(request)
    with response:
        data = json.load(response)
    symbols = []
    for sector in data.get("items") or []:
        for stock in sector.get("stocks") or []:
            symbol = str(stock.get("symbol") or "").strip().upper()
            if SYMBOL.match(symbol) and symbol not in symbols:
                symbols.append(symbol)
    return symbols


def top100_symbols(path=TOP100_FILE):
    """Tickers of the trading-value TOP100 file; [] when it cannot be read."""
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for row in rows:
        symbol = str((row or {}).get("symbol") or "").strip().upper()
        if SYMBOL.match(symbol) and symbol not in out:
            out.append(symbol)
    return out


def lookup(symbol, *, get=None):
    """TradingView logo id for a bare ticker, "" when it has none."""
    if get is None:
        get = tv_get
    quote = ((get("quote/" + symbol) or {}).get("data") or {}).get("data") or {}
    logoid = str(quote.get("logoid") or "").strip()
    return logoid if LOGOID.match(logoid) else ""


def update(symbols, known, *, get=None, sleeper=time.sleep):
    """Ask only for tickers not seen before. Returns (items, asked)."""
    items, asked = dict(known), 0
    for symbol in symbols:
        if symbol in items:
            continue
        if asked:
            sleeper(PACE_SECONDS)
        asked += 1
        try:
            items[symbol] = lookup(symbol, get=get)
        except Exception as exc:          # leave it out; asked again next run
            print("[logos] %s error=%s" % (symbol, type(exc).__name__), flush=True)
    return items, asked


def upload(items, uploader=None):
    if uploader is None:
        from backend.services.r2_news_uploader import upload_file as uploader
    payload = {"ok": True, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               "items": {k: v for k, v in sorted(items.items()) if v}}
    fd, tmp = tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, separators=(",", ":"))
        if not uploader(Path(tmp), object_key=OBJECT_KEY):
            raise RuntimeError("r2_upload_failed")
    finally:
        Path(tmp).unlink(missing_ok=True)
    return payload


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    known = read_state()
    try:
        symbols = industry_symbols()
    except Exception as exc:
        print("[logos] industry_error=" + type(exc).__name__, flush=True)
        return 1
    for symbol in list(FEATURED) + top100_symbols():
        if symbol not in symbols:
            symbols.append(symbol)
    items, asked = update(symbols, known)
    if asked:
        write_state(items)
    payload = upload(items)
    print("[logos] symbols=%d asked=%d with_logo=%d" % (len(symbols), asked, len(payload["items"])), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
