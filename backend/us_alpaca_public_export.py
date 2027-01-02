"""Export operator-enabled AI-written news to a separate R2 feed. Provider licensing is not asserted by this setting."""
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
from backend.us_stock_news_scope import US_NEWS_SYMBOLS, canonical_news_symbol

DB = Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
KEY = "news/stocks/us/ALPACAOWN.json"
# 움직임은 이미 저장된 기사용으로 남긴다(새 기사는 us_alpaca_private.py가 경영으로 분류).
# Shared middle labels; main category is stored independently.
MIDDLE_CATEGORIES = ["일정","투자의견","실적","어닝콜","기술적","왜 올랐어?","왜 하락했어?","움직임","수급","계약","제품","재무","인수합병","경영","법률","지수","가상자산","지표","금리","정책","국제","원자재","경제","ETF"]
CATEGORIES = set(MIDDLE_CATEGORIES)

# A tagged company, holding disclosure, or physical supply/demand is not a trade.
# Require the central headline event and evidence of an actual transaction.
FLOW_EVENT = re.compile(r"""순\s*(?:매수|매도|유입|유출)|(?:주식|지분|보유주식|보유\s*지분|\d[\d,만천백억.\s]*주).{0,25}(?:매수|매도|매입)|(?:매수|매도|매입).{0,24}(?:주식|지분|\d[\d,만천백억.\s]*주)|(?:ETF|펀드|기관|외국인|개인|투자자).{0,24}(?:매수|매도|매입)\s*(?:액|량|세)|미결제\s*약정|공매도\s*(?:잔고|거래량|비중)|(?:옵션|콜|풋).{0,24}(?:거래량|거래\s*계약)|\bnet\s+(?:inflows?|outflows?|buying|selling)\b|\b(?:bought|sold|buys?|sells?|purchased|purchases?|dump(?:s|ed)?|offload(?:s|ed)?|unload(?:s|ed)?)\b.{0,55}\b(?:shares?|stocks?|equity stake)\b|\b(?:shares?|stocks?)\b.{0,30}\b(?:bought|sold|purchased)\b|\bshort interest\b|\b(?:options?|calls?|puts?)\b.{0,24}\b(?:contracts traded|volume|open interest)\b""", re.I)
FLOW_TOPIC = re.compile(r"(?:지분|보유주식|보유\s*지분).{0,22}(?:축소|확대|감소|증가|매도|매수|매입)|\b(?:trim(?:s|med)?|reduce[sd]?|increase[sd]?|cut[st]?|boost[sed]*)\b.{0,50}\b(?:stake|holdings?|position)\b|\b(?:fund|invest(?:ment|s)?|capital|asset management)\b.{0,80}\b(?:buys?|sells?|bought|sold|dump(?:s|ed)?|offload(?:s|ed)?)\b",re.I)
FLOW_NONACTUAL = re.compile(r"매수\s*추천|매도\s*추천|매수\s*의견|매도\s*의견|(?:매수|매도|매입).{0,12}(?:계획|예정|검토|전망|권고|추천|의향)|\b(?:plans?\s+to|intends?\s+to|may|could)\s+(?:buy|sell|purchase)\b|\b(?:buy|sell)\s+rating\b|자사주|인수합병|경영권|\b(?:buybacks?|repurchases?|mergers?|takeovers?|buyouts?)\b",re.I)
POLICY_HEAD = re.compile(r"(?:(?:정부|행정부|대통령|의회|트럼프|연방|백악관|미국|美).{0,100}(?:관세|수입\s*규제|수출\s*통제)|(?:tariffs?|import duties).{0,80}(?:government|president|administration|Trump)|(?:government|president|administration|Trump|U\.?S\.?\s).{0,100}(?:tariffs?|import duties))",re.I)
OWNERSHIP_DISCLOSURE = re.compile(r"의결권|지분율.{0,20}공시|\bvoting rights?\b|\b(?:notification|disclosure) of (?:major )?(?:holdings|voting rights)\b",re.I)

def financial_flow(headline, evidence=""):
    headline=str(headline or "")
    evidence=str(evidence or "")
    if FLOW_NONACTUAL.search(headline):
        return False
    if re.search(r"순\s*(?:유입|유출)|\bnet\s+(?:inflows?|outflows?)\b",headline,re.I) and not re.search(r"ETF|펀드|주식|채권|증권|자금|가상자산|비트코인|거래소|투자자|\b(?:funds?|stocks?|bonds?|equities|capital|bitcoin|crypto|exchanges?|investors?)\b",headline+" "+evidence[:700],re.I):
        return False
    if not (FLOW_EVENT.search(headline) or FLOW_TOPIC.search(headline)):
        return False
    # A title that names a real transaction is sufficient for headline-only
    # sources. A change of holdings needs explicit transaction evidence.
    return bool(FLOW_EVENT.search(headline) or FLOW_EVENT.search(evidence))

def alpaca_category(result, raw, title, summary, keyword):
    category=result.get("category")
    source_title=str(raw.get("headline") or "")
    source_body=" ".join(str(raw.get(k) or "") for k in ("summary","body"))
    if re.match(r"^(?:미(?:국)?\s*(?:정부|행정부|대통령|의회)|美\s*(?:정부|행정부|대통령)|미국\s*[,，]|(?:도널드\s+)?트럼프|백악관|미국\s+(?:관세|수입|수출))",title) and POLICY_HEAD.search(title) and (not source_title or POLICY_HEAD.search(source_title) or (
        re.search(r"관세|수입\s*규제|수출\s*통제|\btariffs?\b|\bimport duties\b",source_title,re.I)
        and POLICY_HEAD.search(source_title+" "+source_body[:700]))):
        return "원자재" if re.search(r"정제동|구리|알루미늄|원유|천연가스|금값|은값|대두|옥수수|\bcopper\b|\balumini?um\b|\bcrude oil\b|\bnatural gas\b",title+" "+source_title,re.I) else "정책"
    # The source headline/lead and the generated article must both support an
    # actual trading event. Do not let incidental flow in a different story win.
    if financial_flow(title, summary) and (
        not source_title or financial_flow(source_title,source_body)):
        return "수급"
    if category=="수급":
        if re.match(r"^(?:정제동|구리|알루미늄|원유|천연가스|금값|은값|대두|옥수수)(?:\s|,|가|의)",title) and re.search(r"공급|수요|수입|수출|생산|재고|가격|선물|관세",title) and (not source_title or re.search(r"\b(?:copper|alumini?um|crude oil|natural gas|gold|silver|soybeans?|corn)\b",source_title,re.I)):
            return "원자재"
        if OWNERSHIP_DISCLOSURE.search(title+" "+keyword+" "+summary) and (
            not source_title or OWNERSHIP_DISCLOSURE.search(source_title+" "+source_body)):
            return "경영"
        return None
    return category




def paragraphs(result):
    """Preserve every model-supplied nonempty paragraph; retain legacy fallback formatting."""
    lines = result.get("lines")
    if isinstance(lines, list) and bool(lines) and all(isinstance(s,str) and s.strip() for s in lines):
        return [" ".join(s.split()) for s in lines]
    summary = str(result.get("summary") or "").strip()
    parts = [s.strip() for s in re.split(r"\n\s*\n|(?<=[다요죠음됨함]\.)\s+", summary) if s.strip()]
    return [parts[0], " ".join(parts[1:])] if len(parts) >= 2 else parts

def korean_article(title, paragraphs, keyword):
    """Reject untranslated model output, not English company/model identifiers.

    The product is a Korean article. Every text field must contain Hangul,
    and substantial paragraphs must not be predominantly Latin prose.
    Do not change or delete the original private record.
    """
    fields = [title, *paragraphs, keyword]
    if not paragraphs:
        return False
    for field in fields:
        hangul = len(re.findall(r"[가-힣]", str(field or "")))
        latin = len(re.findall(r"[A-Za-z]", str(field or "")))
        if not hangul or latin > max(40, 2 * hangul):
            return False
    return True


def valid_profile(value):
    return isinstance(value, str) and 5 <= len(value.strip()) <= 160 and "\n" not in value and "\r" not in value

def shared_profiles(db_path=DB):
    """Read the existing stock-analysis introductions without changing its state."""
    out = {}
    paths = [(Path(db_path).parent.parent / "us-news-ai-state.json", True),
             (Path(__file__).resolve().parent / "data/us/company_intros.json", False)]
    for path, state in paths:
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
            if state: obj = obj.get("profiles", {})
            if isinstance(obj, dict):
                out.update({k:v.strip() for k,v in obj.items() if valid_profile(v)})
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    return out

def cached_profiles(db):
    try:
        return {k:v for k,v in db.execute("SELECT symbol,intro FROM company_profiles") if valid_profile(v)}
    except sqlite3.OperationalError:
        return {}


def grounded_keyword(title, summary, keyword):
    """Correct only positively identified omissions of the event's object/final state.

    The complete title and body must agree. All other model keywords are left
    intact (no second AI request, broad rewrite, truncation or new rejection).
    """
    if (
        re.search(r"모델 접근.{0,20}(?:중단|차단).{0,12}(?:복원|복구|재개)", title)
        and re.search(r"(?:접근|권한).{0,45}(?:복원|복구|재개)", summary)
        and re.search(r"(?:접근|모델).{0,18}(?:중단|차단)", keyword)
        and not re.search(r"복원|복구|재개", keyword)
    ):
        restored = re.sub(r"\b일시\s+", "", keyword).strip() + " 후 복원"
        # Keep the specific model rather than discarding its name.
        restored = re.sub(r"\bAnthropic\b", "앤트로픽", restored, flags=re.I)
        if 3 <= len(restored.split()) <= 6:
            return restored
        return keyword
    if (
        re.search(r"아마존|AWS", title)
        and re.search(r"B200.{0,25}예약.{0,20}(?:가격|요금).{0,8}인상", title, re.I)
        and re.search(r"예약.{0,60}(?:가격|요금)", summary)
        and re.search(r"시간당", summary)
        and re.search(r"B200.{0,18}가격.{0,8}인상", keyword, re.I)
        and not re.search(r"예약|용량|요금", keyword)
    ):
        return "AWS B200 예약 요금 인상"
    return keyword


def taxonomy_metadata(result):
    # Only normalized name/ID pairs stamped by the collector are exported.
    version=result.get("taxonomy_version")
    if not isinstance(version,str) or not version.strip():
        return {}
    tags={}
    for labels,ids in (("related_sectors","related_sector_ids"),("related_themes","related_theme_ids")):
        names,keys=result.get(labels),result.get(ids)
        if (isinstance(names,list) and isinstance(keys,list) and names
                and len(names)==len(keys) and all(isinstance(v,str) and v.strip() for v in names+keys)):
            tags[labels]=names
            tags[ids]=keys
    if tags:tags["taxonomy_version"]=version
    return tags


def build_feed(db_path=DB, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    with sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True) as db:
        profiles = {**cached_profiles(db), **shared_profiles(db_path)}
        rows = db.execute(
            "SELECT id, created, ticker, input, result, analyzed_at FROM news "
            "WHERE status='private_ready' AND created>=? AND created<=? "
            "ORDER BY created DESC LIMIT 200",
            (now.timestamp()-86400, now.timestamp()+300),
        ).fetchall()
    items = []
    for ident, created, ticker, inp, out, analyzed_at in rows:
        # Approved dynamic admissions remain visible for the normal 24h even as rankings change.
        # Keep legacy fixed-scope validation for older unstamped records.
        try:
            raw, result = json.loads(inp), json.loads(out)
            dynamic=raw.get("scope")=="turnover_top100"
            if not dynamic and canonical_news_symbol(ticker) not in US_NEWS_SYMBOLS:
                continue
            title, keyword = (str(result.get(k) or "").strip() for k in ("title", "keyword"))
            lines = paragraphs(result)
            summary = "\n\n".join(lines)
            keyword = grounded_keyword(title, summary, keyword)
            category = alpaca_category(result, raw, title, summary, keyword)
            if result.get("publish") is not True or not all((title, summary, keyword)) or category not in CATEGORIES or not korean_article(title, lines, keyword):
                continue
            tickers = raw.get("tickers") or [ticker]
            tickers = list(dict.fromkeys(s for s in tickers if isinstance(s,str) and
                (dynamic and re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}",s) or canonical_news_symbol(s) in US_NEWS_SYMBOLS)))[:5]
            if not tickers:
                continue
            # The source may tag related companies, but a commodity/government
            # article does not acquire a stock identity from that tag alone.
            # Keep a verified related company only if named in the article.
            if category in {"정책","원자재","금리","지표","지수","국제","경제","가상자산","ETF"}:
                names={ticker:str(raw.get("name") or "")}
                tickers=[s for s in tickers if names.get(s) and re.sub(r"\s+","",names[s]) in re.sub(r"\s+","",title+" "+summary)]
            items.append({**taxonomy_metadata(result), "id": hashlib.sha256(("alpaca:"+str(ident)).encode()).hexdigest()[:16],
                          "source": "개미지티피", "main_category": "종목", "category": category, "title": title,
                          "summary": summary, "body": summary, "article_format": "ai_body",
                          "company_profiles": {s:profiles[s] for s in tickers if s in profiles},
                          "keyword": keyword[:60], "issues": [keyword[:40]],
                          "tickers": tickers, "url": "", "markets": [],
                          "published_at": dt.datetime.fromtimestamp(created, dt.timezone.utc).isoformat(),
                          "ai_analyzed_at": dt.datetime.fromtimestamp(analyzed_at, dt.timezone.utc).isoformat() if analyzed_at else ""})
        except (ValueError, TypeError, AttributeError):
            continue
    return {"ok": True, "publication_enabled": True, "generated_at": now.isoformat(), "items": items}

_last_signature = None

def publish_if_changed(db_path=DB, uploader=None):
    global _last_signature
    if os.environ.get("ALPACA_PUBLIC_NEWS_ENABLED") != "true":
        return False
    feed = build_feed(db_path)
    signature = hashlib.sha256(json.dumps(feed["items"], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if signature == _last_signature:
        return False
    if uploader is None:
        from backend.us_macro_news import upload_json as uploader
    uploader(feed, KEY)
    _last_signature = signature
    print("ALPACA_EXPORT_COUNT="+str(len(feed["items"])), flush=True)
    return True

def main():
    if os.environ.get("ALPACA_PUBLIC_NEWS_ENABLED") != "true":
        print("ALPACA_EXPORT_DISABLED", flush=True)
        return 0
    publish_if_changed()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
