"""US popular-stock/ETF one-off 10% surge alerts. No AI calls and no quote API."""
from __future__ import annotations
import datetime as dt
import json
import math
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from zoneinfo import ZoneInfo
from backend.broadcast_us_popular import market_open, OBJECT_KEY as RANK_KEY, slot_identity, snapshot_matches_slot

KST = ZoneInfo("Asia/Seoul")
NY = ZoneInfo("America/New_York")
PUBLIC_KEY = "news/stocks/us/POPULARSURGE.json"
EXTRA_KEY = "private/broadcast-popular/us-stock-profiles.json"
PROFILE_KEY = "news/ai/us/PROFILES.json"
ROOT = Path(__file__).resolve().parent
SYMBOL = re.compile(r"[A-Z][A-Z0-9.\-]{0,14}")
# Existing US stock taxonomy snapshot, already registered before the first trial session.
BASELINE = frozenset("AAPL ABBV ABNB ABT ACN ADBE ADI ADSK AMAT AMD AMGN AMZN ANET ANT APP ARM ASML AVAV AVGO AXON BA BAC BE BKNG BLK BRK.A BRK.B BRKB C CAT CDNS CEG CLSK COIN COST CPB CRM CRWD CRWV CSCO CVX DDOG DE DELL DG DIS DLTR FTNT GE GEV GILD GIS GOOG GOOGL GS HD HON HOOD HPE HPQ IBM INTC INTU IONQ IREN ISRG JNJ JPM KLAC KO KR LIN LLY LMT LNG LOW LRCX LULU MA MARA MCD MCHP MDB MDT META MRK MRNA MRVL MS MSFT MSTR MU NEE NFLX NKE NOW NVDA NVO NXPI ON ORCL PANW PEP PFE PG PLTR PM PYPL QCOM RIOT RKLB RTX SBUX SCHW SHOP SKHY SMCI SNDK SNOW SNPS SPCX SPGI STX T TGT TMO TSLA TSM TXN UBER UNH UNP V VRT VST VZ WDAY WDC WFC WMT XOM ZS".split())
MAX_ITEMS = 400

def stamp(value):
    try:
        t = dt.datetime.fromisoformat(str(value))
        return t.astimezone(KST) if t.tzinfo else None
    except (ValueError, TypeError):
        return None

def session_day(value):
    t = value.astimezone(KST)
    return (t.date() - dt.timedelta(days=1) if t.hour < 8 else t.date()).isoformat()

def final_sound(name):
    c = name[-1]
    return (0xAC00 <= ord(c) <= 0xD7A3 and (ord(c)-0xAC00)%28 != 0) or c.upper() in "LMNR"

def word(name, topic=False):
    return name + (("은" if final_sound(name) else "는") if topic else ("이" if final_sound(name) else "가"))

def clean_text(x, limit=200):
    return x.strip() if isinstance(x, str) and x.strip() and len(x.strip()) <= limit and not any(c in x for c in "\r\n<>") else ""

def registry_file(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def read_optional(read, key):
    try:
        return read(key)
    except HTTPError as e:
        if e.code == 404:
            return {}
        raise

def profiles(read, day):
    """Resolve only registered and previously listed companies. Don't invent descriptions."""
    etfs = registry_file(ROOT / "data/us/etf_profiles.json")
    taxonomy = registry_file(ROOT / "data/stock_sector_theme.json")
    saved = read_optional(read, PROFILE_KEY)
    extras = read_optional(read, EXTRA_KEY)
    saved_items = saved.get("items", {}) if saved.get("ok") is True else {}
    extra_items = extras.get("items", {}) if extras.get("version") == 1 else {}
    rows = {}
    for e in etfs.get("items", []):
        ticker = e.get("ticker")
        intro = clean_text(e.get("broadcast_intro"))
        # These 28 ETFs were already registered in the pre-existing Dec 17 table.
        if ticker and SYMBOL.fullmatch(ticker) and intro and (e.get("constituents_as_of") or "2026-12-17") < day:
            rows[ticker] = {"name": ticker, "intro": word(ticker, True) + " " + intro, "kind": "etf"}
    for e in taxonomy.get("stocks", []):
        ticker = e.get("ticker")
        name = clean_text(e.get("name_ko"), 80)
        business = clean_text(e.get("main_business"), 100)
        if not ticker or ticker not in BASELINE or e.get("market") == "KR" or day <= "2026-12-17" or not name or not business:
            continue
        intro = clean_text(saved_items.get(ticker, {}).get("intro"))
        if not intro:
            intro = word(name, True) + " " + business + " 등을 주요 사업으로 하는 기업이다."
        rows[ticker] = {"name": name, "intro": intro, "kind": "stock"}
    # Existing saved American company introductions are used for baseline-listed stocks
    # even if the local taxonomy file is unavailable. The rank identity supplies the name.
    for ticker in BASELINE:
        intro = clean_text(saved_items.get(ticker, {}).get("intro"))
        if day > "2026-12-17" and intro and ticker not in rows:
            rows[ticker] = {"name": "", "intro": intro, "kind": "stock"}
    # Independently verified stock profiles, including listing evidence for previously unseen stocks.
    for ticker, e in extra_items.items():
        if not SYMBOL.fullmatch(str(ticker)) or not isinstance(e, dict) or ticker in rows:
            continue
        name, intro = clean_text(e.get("name_ko"), 80), clean_text(e.get("intro"))
        first, url = e.get("listed_before"), e.get("source_url")
        if name and intro and isinstance(first, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", first) and first < day and isinstance(url,str) and url.startswith("https://"):
            rows[ticker] = {"name": name, "intro": intro, "kind": "stock"}
    return rows

def load_book(read, now):
    data = read_optional(read, PUBLIC_KEY)
    if not data:
        return []
    if data.get("ok") is not True or not isinstance(data.get("items"), list):
        raise ValueError("us_surge_invalid_book")
    kept = []
    for row in data["items"]:
        t = stamp(row.get("published_at")) if isinstance(row, dict) else None
        if t is None or not SYMBOL.fullmatch(str(row.get("ticker"))) or row.get("stage") not in ("10","down10") or not row.get("session_date"):
            raise ValueError("us_surge_invalid_row")
        if t >= now-dt.timedelta(hours=24):
            kept.append(row)
    return kept

def make_articles(snapshot, now, book, known):
    now = now.astimezone(KST)
    mark = stamp(snapshot.get("rank_as_of")) if isinstance(snapshot,dict) else None
    if (not market_open(now) or not mark or not market_open(mark) or not -30 <= (now-mark).total_seconds() <= 180
            or session_day(mark) != session_day(now) or snapshot.get("ok") is not True
            or snapshot.get("market") != "us" or snapshot.get("window") != "1m"):
        return [], []
    ranks = snapshot.get("items")
    if not isinstance(ranks,list) or len(ranks) != 20 or [r.get("rank") for r in ranks] != list(range(1,21)):
        return [], []
    day = session_day(mark)
    done = {r["ticker"] for r in book if r["session_date"] == day}
    added, pending = [], []
    for row in ranks:
        ticker = row.get("symbol")
        change = row.get("change_pct")
        name = clean_text(row.get("name"), 80)
        if not isinstance(ticker,str) or not SYMBOL.fullmatch(ticker) or ticker in done or not name or isinstance(change,bool) or not isinstance(change,(int,float)) or not math.isfinite(change) or abs(change)<10:
            continue
        p = known.get(ticker)
        if not p:
            pending.append(ticker)
            continue
        # ETF ticker is its approved display name. Stocks use the saved Korean name, not raw codes.
        display = p["name"] or name
        if p["kind"] == "stock" and display == ticker and ticker not in {"AMD","ASML","IBM","TSMC","RTX","KLA","NXP","SAP","ARM"}:
            pending.append(ticker)
            continue
        direction = "급등" if change>0 else "급락"
        stage = "10" if change>0 else "down10"
        keyword = f"{int(abs(change))}% 이상 {direction}"
        added.append({"id":f"us-popular-surge-{day}-{ticker}-{stage}",
            "session_date":day,"stock_name":display,"ticker":ticker,"kind":p["kind"],"stage":stage,
            "change_pct":change,"lines":[f"{word(display)} {keyword}했다.",p["intro"]],
            "keyword":keyword,"format_version":1,
            "published_at":now.isoformat(timespec="seconds"),"rank_as_of":mark.isoformat(timespec="seconds")})
        done.add(ticker)
        if len(book)+len(added)>=MAX_ITEMS:
            break
    return added, pending

def process(read, write, now=None):
    now = (now or dt.datetime.now(KST)).astimezone(KST)
    if not market_open(now):
        return {"published":0,"pending":[]}
    snapshot = read_optional(read,RANK_KEY)
    mark = stamp(snapshot.get("rank_as_of"))
    if not mark or not -30 <= (now-mark).total_seconds() <=180 or session_day(mark)!=session_day(now):
        return {"published":0,"pending":[]}
    # Do not touch the article store or profiles when there are no threshold candidates.
    if not any(isinstance(r.get("change_pct"),(int,float)) and not isinstance(r.get("change_pct"),bool) and abs(r["change_pct"])>=10 for r in snapshot.get("items",[])):
        return {"published":0,"pending":[]}
    book = load_book(read, now)
    done = {r["ticker"] for r in book if r["session_date"]==session_day(now)}
    if all(r.get("symbol") in done for r in snapshot.get("items",[]) if isinstance(r.get("change_pct"),(int,float)) and abs(r["change_pct"])>=10):
        return {"published":0,"pending":[]}
    approved = profiles(read,session_day(now))
    added,pending = make_articles(snapshot,now,book,approved)
    if added:
        write({"ok":True,"items":added+book},PUBLIC_KEY)
    return {"published":len(added),"pending":pending}

def main():
    from backend.us_news_shared import read_r2_json, upload_json
    from backend.services import r2_news_uploader as uploader
    from types import SimpleNamespace
    account = str(uploader.ACCOUNT_ID)
    if not re.fullmatch(r"[a-f0-9]{32}",account) or uploader.BUCKET!="gaemigtp-news-data":
        raise ValueError("unexpected_r2_destination")
    client = SimpleNamespace(ACCOUNT_ID=account, BUCKET=uploader.BUCKET, ENDPOINT=f"https://{account}.r2.cloudflarestorage.com", _sign=uploader._sign)
    def read(key):
        if key not in {RANK_KEY,PUBLIC_KEY,PROFILE_KEY,EXTRA_KEY}: raise ValueError("invalid_surge_read_key")
        return read_r2_json(key,uploader=client)
    def write(payload,key):
        if key!=PUBLIC_KEY: raise ValueError("invalid_surge_write_key")
        return upload_json(payload,key)
    last = None
    while True:
        now=dt.datetime.now(KST)
        identity=slot_identity(now)
        if identity and identity != last:
            try:
                rank_data=read_optional(read,RANK_KEY)
                mark=stamp(rank_data.get("rank_as_of"))
                if snapshot_matches_slot(rank_data,identity) and mark and -30 <= (now-mark).total_seconds() <= 180:
                    last=identity
                    # Preserve the existing threshold alerts at scheduled samples,
                    # not a separate one-minute market or R2 poll.
                    result=process(lambda key: rank_data if key==RANK_KEY else read(key),write,now)
                    print("US_POPULAR_SURGE="+json.dumps(result),flush=True)
            except Exception as e:
                print("US_POPULAR_SURGE_ERROR="+type(e).__name__,flush=True)
        time.sleep(30)

if __name__=="__main__":
    main()
