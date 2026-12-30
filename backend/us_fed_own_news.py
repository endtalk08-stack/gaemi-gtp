"""Independent Federal Reserve factual-news engine.

Uses the existing official Fed schedule and official Fed RSS feeds. The market
analysis prompt/validator is never imported. A one-off -- main() test remains
read-only; scheduled publishing is invoked by the existing US calendar timer.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
# Read-only smoke test of the exact official speech HTML structure.
TEST_URL = "https://www.federalreserve.gov/newsevents/speech/bowman20261125a.htm"
RSS_FEEDS = {
    "speech": "https://www.federalreserve.gov/feeds/speeches.xml",
    "testimony": "https://www.federalreserve.gov/feeds/testimony.xml",
}
STATE_PATH = Path("/var/lib/gaemigtp-news/us-fed-own-news-state.json")
FED_TZ = ZoneInfo("America/New_York")
POLL_INTERVAL = dt.timedelta(minutes=5)
EVENT_MAX_AGE = dt.timedelta(hours=48)
AI_RETRY_INTERVAL = dt.timedelta(minutes=20)
MAX_AI_ATTEMPTS = 3
MAX_BODY_CHARS = 36000
MAX_FEED_ITEMS = 250

SYSTEM_PROMPT = """연방준비제도(Fed)의 공식 원문을 읽고 한국어 자체뉴스를 작성하라.
별도의 뉴스 제목이나 헤드라인은 만들지 마라.
lines 배열에는 원문 전체 내용을 읽고 발표의 내용과 설명을 자연스럽게 이어 쓴 한국어 요약 문장 두 개만 넣어라.
lines 배열은 반드시 문자열 원소 두 개만 포함해야 한다. "keyword", "키워드", 콜론(:) 또는 키워드 문구를 lines 배열에 넣지 마라.
키워드 나열이나 한 줄짜리 핵심 문구가 아니라, 원문에서 확인되는 사실을 독자가 이해할 수 있는 완결된 서술형 문장 두 개로 요약하라.
첫 문장에는 발표의 주요 내용과 중요한 수치·결정을 담고, 두 번째 문장에는 원문에 이어지는 세부 내용·근거·전망을 자연스럽게 연결하라. 원문에 없는 내용을 억지로 채우지 마라.
keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 한국어 문구 하나로 요약해. 키워드는 3~6어절로 작성해.
keyword도 반드시 자연스러운 한국어 문구로 작성하라. 영어 키워드는 사용하지 마라. 단, 고유명사와 공식 약어는 예외로 한다.
인명·기관명·기업명·지명 등 고유명사는 원문 철자를 기준으로 확인하라. 표준 한글 표기가 확실한 경우에만 한글로 쓰고, 확실하지 않으면 원문 영어 이름과 약어를 그대로 병기하라. 발음만으로 임의 음역하거나 비슷한 이름으로 바꾸지 마라.
발언자의 직함·이름, 발표 내용, 수치와 전망을 원문대로 구분하라.
원문에 없는 원인·해석·시장 방향·투자 의견을 만들지 마라.
인사말, 행사 소개, 반복 문구보다 실제 정책·경제·금융 관련 발언을 우선하라.
원문에 실질적인 경제·통화·금융 관련 내용이 부족하면 내용을 지어내지 말고 생성하지 마라.
반드시 lines와 keyword만 포함한 JSON 객체로 응답하라. lines는 두 문자열만 담는 배열이고, keyword는 배열 바깥에 있는 별도 문자열 필드다.
형식 예시: {"lines":["원문에서 확인되는 주요 내용을 설명하는 첫 번째 완결된 문장.","원문에서 확인되는 관련 세부 내용과 전망을 설명하는 두 번째 완결된 문장."],"keyword":"한국어 문구"}
키워드를 만들기 어렵다면 keyword는 빈 문자열로 두고, 두 문장 요약은 반드시 작성하라.
지정된 JSON 객체 외의 설명이나 마크다운은 출력하지 마라."""

SPEAKER_NAMES = {
    "Jerome H. Powell": "제롬 파월", "Jerome Powell": "제롬 파월",
    "Kevin Warsh": "케빈 워시", "Michelle W. Bowman": "미셸 보먼",
    "Lisa D. Cook": "리사 쿡", "Christopher J. Waller": "크리스토퍼 월러",
    "Philip N. Jefferson": "필립 제퍼슨", "Michael S. Barr": "마이클 바",
    "Mary C. Daly": "메리 데일리", "Austan D. Goolsbee": "오스턴 굴스비",
    "Neel Kashkari": "닐 카시카리", "Raphael W. Bostic": "라파엘 보스틱",
    "Beth M. Hammack": "베스 해맥", "Lorie K. Logan": "로리 로건",
}
KOREAN_TO_ENGLISH = {ko: en for en, ko in SPEAKER_NAMES.items()}
STOP_WORDS = {
    "about", "after", "before", "during", "from", "into", "that", "their",
    "there", "these", "this", "those", "with", "without", "remarks", "speech",
    "testimony", "governor", "chair", "vice", "supervision", "federal", "reserve",
    "board", "committee", "meeting", "discussion", "opening",
}


def official_url(url):
    p = urllib.parse.urlsplit(str(url or ""))
    if p.scheme != "https" or p.netloc.lower() != "www.federalreserve.gov":
        raise ValueError("not_fed_official_url")
    html_path = p.path.startswith("/newsevents/") and p.path.endswith(".htm")
    monetary_path = p.path.startswith("/monetarypolicy/") and p.path.endswith(".htm")
    transcript_pdf = (p.path.startswith("/mediacenter/files/FOMCpresconf")
                      and p.path.endswith(".pdf"))
    if not (html_path or monetary_path or transcript_pdf):
        raise ValueError("not_fed_official_content")
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, p.query, ""))


def fetch_official(url, *, timeout=30, opener=urllib.request.urlopen, limit=2_000_000):
    url = official_url(url)
    request = urllib.request.Request(
        url, headers={"User-Agent": "gaemiGTP-fed-news/1.0", "Accept": "text/html,application/pdf,*/*"})
    with opener(request, timeout=timeout) as response:
        final_url = official_url(response.geturl() if hasattr(response, "geturl") else url)
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("official_response_too_large")
    return final_url, raw


class FedArticle(HTMLParser):
    """Read only the official article area, retaining paragraphs and list items."""
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.article_depth = None
        self.item_depth = None
        self.parts = []
        self.paragraphs = []
        self.title = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if self.item_depth is not None and tag == "br":
                self.parts.append(" ")
            return
        self.stack.append(tag)
        depth = len(self.stack)
        if self.article_depth is None and (dict(attrs).get("id") == "article" or tag == "article"):
            self.article_depth = depth
        if self.article_depth is not None and self.item_depth is None and tag in {"p", "li", "h3"}:
            self.item_depth = depth
            self.parts = []

    def handle_startendtag(self, tag, attrs):
        if tag not in self.VOID:
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self.item_depth is not None and not any(t in {"script", "style"} for t in self.stack):
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag not in self.stack:
            return
        depth = len(self.stack) - self.stack[::-1].index(tag)
        if self.item_depth is not None and depth <= self.item_depth:
            value = re.sub(r"\s+", " ", "".join(self.parts)).strip()
            item_tag = self.stack[self.item_depth - 1]
            if item_tag == "h3" and not self.title:
                self.title = value
            elif len(value) >= 25 and not re.match(
                r"(?i)^(for release|for immediate release|for media inquiries|last update|attachment|share this|implementation note issued)",
                value,
            ):
                self.paragraphs.append(value)
            self.item_depth = None
            self.parts = []
        if self.article_depth is not None and depth <= self.article_depth:
            self.article_depth = None
        del self.stack[depth - 1:]


def parse_article(raw_html):
    parser = FedArticle()
    parser.feed(raw_html)
    parser.close()
    body = "\n\n".join(dict.fromkeys(parser.paragraphs))
    if len(body) < 100:
        raise ValueError("official_article_missing")
    if len(body) > MAX_BODY_CHARS:
        raise ValueError("official_article_needs_long_document_handling")
    return parser.title, body


def fetch_article(url, *, opener=urllib.request.urlopen, fallback_title=""):
    final_url, raw = fetch_official(url, opener=opener)
    title, body = parse_article(raw.decode("utf-8", errors="replace"))
    return {"url": final_url, "title": title or fallback_title, "body": body}


def fetch_minutes(event, *, opener=urllib.request.urlopen):
    """Resolve the scheduled release to its exact, official minutes HTML."""
    when = parse_datetime(event.get("time"))
    if when is None:
        raise ValueError("fed_minutes_time_missing")
    release_day = when.astimezone(FED_TZ).date()
    release_url = "https://www.federalreserve.gov/newsevents/pressreleases/monetary%sa.htm" % release_day.strftime("%Y%m%d")
    _, raw = fetch_official(release_url, opener=opener)
    release = raw.decode("utf-8", errors="replace")
    if not re.search(r"Minutes of the Federal Open Market Committee", release, re.I):
        raise ValueError("fed_minutes_release_not_confirmed")
    matches = set(re.findall(r'href\s*=\s*["\'](/monetarypolicy/fomcminutes(\d{8})\.htm)["\']', release, re.I))
    if len(matches) != 1:
        raise ValueError("fed_minutes_link_not_unique")
    path, date_text = matches.pop()
    meeting_day = dt.datetime.strptime(date_text, "%Y%m%d").date()
    if not 0 < (release_day - meeting_day).days <= 45:
        raise ValueError("fed_minutes_meeting_date_mismatch")
    final_url, raw = fetch_official(urllib.parse.urljoin(release_url, path), opener=opener)
    if urllib.parse.urlsplit(final_url).path.lower() != path.lower():
        raise ValueError("fed_minutes_redirect_mismatch")
    parser = FedArticle()
    parser.feed(raw.decode("utf-8", errors="replace"))
    parser.close()
    if "minutes of the federal open market committee" not in parser.title.lower():
        raise ValueError("fed_minutes_article_title_mismatch")
    paragraphs = list(dict.fromkeys(parser.paragraphs))
    # Attendance and prior-meeting notation votes are not the policy discussion.
    end = next((i for i, p in enumerate(paragraphs)
                if re.match(r"^(?:Notation Vote|Attendance)\b", p, re.I)), len(paragraphs))
    relevant = paragraphs[:end]
    body = "\n\n".join(relevant)
    if len(body) > MAX_BODY_CHARS:
        start = next((i for i, p in enumerate(relevant)
                      if re.match(r"^(?:Policymakers['’] Discussion|Participants['’] Views|Staff Economic Outlook)", p, re.I)), None)
        if start is None:
            raise ValueError("fed_minutes_policy_section_missing")
        body = "\n\n".join(relevant[start:])
    if not 100 <= len(body) <= MAX_BODY_CHARS:
        raise ValueError("fed_minutes_policy_body_invalid")
    return {"url": final_url, "title": parser.title + " (" + date_text + ")",
            "body": body, "published_at": when.isoformat(), "event_type": "fomc_minutes"}


def fetch_press_conference_transcript(event, *, opener=urllib.request.urlopen):
    """Fetch the Fed's official opening-statement transcript PDF for the scheduled date."""
    when = parse_datetime(event.get("time"))
    if when is None:
        raise ValueError("fed_press_conference_time_missing")
    local_day = when.astimezone(FED_TZ).strftime("%Y%m%d")
    url = "https://www.federalreserve.gov/mediacenter/files/FOMCpresconf%s.pdf" % local_day
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("fed_pdf_parser_unavailable") from None
    final_url, raw = fetch_official(url, opener=opener, limit=8_000_000)
    reader = PdfReader(io.BytesIO(raw))
    pages = [page.extract_text() or "" for page in reader.pages]
    body = "\n".join(pages)
    body = re.sub(r"(?m)^\s*Page\s+\d+\s+of\s+\d+\s*$", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if len(body) < 100:
        raise ValueError("official_press_conference_transcript_missing")
    if len(body) > MAX_BODY_CHARS:
        raise ValueError("official_press_conference_transcript_too_long")
    title_match = re.search(r"Transcript of (.+? Press Conference Opening Statement)", body, re.I)
    title = title_match.group(1) if title_match else "FOMC Press Conference Opening Statement"
    return {"url": final_url, "title": title, "body": body}


def sentence_parts(value):
    """Split a sentence string at sentence-ending punctuation, not decimal points."""
    if not isinstance(value, str):
        return []
    return [part.strip() for part in re.split(r"(?<![A-Z]\.)(?<=[.!?])\s+(?=[가-힣A-Z(])", value.strip()) if part.strip()]


def correct_known_name_variants(value):
    """Correct only the Fed proper-noun misspelling observed in live 20B output."""
    if not isinstance(value, str):
        return value
    return value.replace("시리콘밸리은행", "실리콘밸리은행").replace("시리콘밸리 은행", "실리콘밸리은행")


def normalize(result):
    if not isinstance(result, dict):
        raise ValueError("invalid_summary")
    raw_lines = result.get("lines")
    if isinstance(raw_lines, str):
        raw_lines = [raw_lines]
    if not isinstance(raw_lines, list) or not raw_lines or not all(isinstance(x, str) and x.strip() for x in raw_lines):
        raise ValueError("invalid_summary_lines")
    keyword = result.get("keyword")
    keyword = keyword.strip().lstrip("#").strip()[:60] if isinstance(keyword, str) else ""
    # GPT-OSS 20B can append a "keyword: ..." label as extra array elements.
    # Recover that separate field instead of treating it as a third sentence.
    if len(raw_lines) > 2:
        tail = [part.strip() for part in raw_lines[2:] if part.strip()]
        marker = re.match(r"^(?:keyword|키워드)\s*[:：]?\s*(.*)$", tail[0], flags=re.IGNORECASE) if tail else None
        if not marker:
            raise ValueError("invalid_summary_lines")
        tail_keyword = " ".join([marker.group(1), *tail[1:]]).strip()
        tail_keyword = re.sub(r"^[:：]\s*", "", tail_keyword).strip()
        if tail_keyword and not keyword:
            keyword = tail_keyword[:60]
        raw_lines = raw_lines[:2]
    keyword = correct_known_name_variants(keyword)
    lines = []
    for value in raw_lines:
        lines.extend(correct_known_name_variants(part) for part in sentence_parts(value.replace("。", ".")))
    if len(lines) != 2:
        raise ValueError("invalid_summary_lines")
    return {
        "lines": lines,
        "keyword": keyword,
    }


def summarize(article, *, api_key=None, opener=urllib.request.urlopen):
    official_url(article["url"])
    body = article["body"]
    if not isinstance(body, str) or not 100 <= len(body) <= MAX_BODY_CHARS:
        raise ValueError("invalid_official_body")
    key = api_key or os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("groq_key_missing")
    payload = {
        "model": MODEL, "temperature": 0.2, "max_completion_tokens": 1800,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + ("\nFOMC 의사록의 회의 날짜와 공개 날짜를 구분하고, 당시 결정과 향후 정책에 대한 참가자들의 의견 및 물가·고용 판단을 중심으로 작성하라. 새 금리 결정으로 오인시키지 말고 키워드에 연준 의사록을 포함하라." if article.get("event_type") == "fomc_minutes" else "")},
            {"role": "user", "content": "공식 출처: " + article["url"] +
             "\n원문 제목: " + article.get("title", "") + "\n원문:\n" + body},
        ],
    }
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "User-Agent": "gaemiGTP-market-ai/1.0"},
        method="POST")
    try:
        with opener(req, timeout=60) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raw = exc.read(2048).decode("utf-8", errors="replace")
        try:
            error = json.loads(raw).get("error", {}).get("message", raw)
        except (ValueError, AttributeError):
            error = raw
        error = re.sub(r"\s+", " ", str(error)).strip()[:500]
        raise RuntimeError("groq_http_" + str(exc.code) + ": " + error) from None
    choice = data["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise RuntimeError("incomplete_ai_response")
    raw_content = choice["message"]["content"]
    try:
        parsed = json.loads(raw_content)
    except (TypeError, ValueError):
        raise RuntimeError("groq_invalid_json: " + str(raw_content)[:2000]) from None
    try:
        result = normalize(parsed)
    except ValueError as exc:
        diagnostic = json.dumps(parsed, ensure_ascii=False)[:3000]
        raise RuntimeError(str(exc) + ": " + diagnostic) from None
    result.update(
        source_url=article["url"], source_title=article.get("title", ""),
        generated_at=dt.datetime.now(dt.timezone.utc).isoformat(),
        model=data.get("model") or MODEL, usage=data.get("usage") or {},
    )
    return result


def parse_datetime(value):
    if isinstance(value, dt.datetime):
        return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _local_name(tag):
    return str(tag).split("}", 1)[-1].split(":", 1)[-1].lower()


def _element_text(element):
    return " ".join(t.strip() for t in element.itertext() if t and t.strip())


def parse_feed(raw, feed_type, now=None):
    if feed_type not in RSS_FEEDS:
        raise ValueError("unknown_fed_feed_type")
    now = now or dt.datetime.now(dt.timezone.utc)
    root = ET.fromstring(raw)
    out = []
    for item in root.iter():
        if _local_name(item.tag) not in {"item", "entry"}:
            continue
        fields = {_local_name(child.tag): child for child in list(item)}
        title = html.unescape(_element_text(fields.get("title", ET.Element("title")))).strip()
        link_node = fields.get("link")
        link = ""
        if link_node is not None:
            link = (link_node.attrib.get("href") or _element_text(link_node)).strip()
        published_raw = ""
        for key in ("pubdate", "published", "updated", "date"):
            if key in fields:
                published_raw = _element_text(fields[key])
                if published_raw:
                    break
        published = None
        if published_raw:
            try:
                published = parsedate_to_datetime(published_raw)
            except (TypeError, ValueError):
                published = parse_datetime(published_raw)
        if published is None:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=dt.timezone.utc)
        published = published.astimezone(dt.timezone.utc)
        if published > now + dt.timedelta(hours=1) or now - published > dt.timedelta(days=7):
            continue
        try:
            link = official_url(link)
        except ValueError:
            continue
        description = html.unescape(_element_text(fields.get("description", ET.Element("description"))))
        out.append({
            "feed_type": feed_type, "title": title[:300], "url": link,
            "published_at": published.isoformat(), "description": description[:1500],
        })
    return out[:MAX_FEED_ITEMS]


def fetch_feed(url, *, opener=urllib.request.urlopen):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.netloc != "www.federalreserve.gov" or not p.path.startswith("/feeds/"):
        raise ValueError("not_fed_official_feed")
    request = urllib.request.Request(url, headers={"User-Agent": "gaemiGTP-fed-news/1.0", "Accept": "application/rss+xml,application/xml,*/*"})
    with opener(request, timeout=25) as response:
        return response.read(2_000_001)


def _speaker_english(value):
    value = str(value or "").strip()
    if value in KOREAN_TO_ENGLISH:
        value = KOREAN_TO_ENGLISH[value]
    value = re.sub(r"(?i)^(?:by\s+)?(?:vice chair for supervision|vice chair|chairman|chair|governor|president)\s+", "", value)
    return value.split(",", 1)[0].strip()


def _speaker_last_name(value):
    english = _speaker_english(value)
    names = re.findall(r"[A-Za-z][A-Za-z.'’-]*", english)
    return names[-1].strip(".").lower() if names else ""


def _detail_tokens(value):
    text = str(value or "").split(" · At ", 1)[0].lower()
    words = re.findall(r"[a-z][a-z'-]{2,}", text)
    return {w for w in words if w not in STOP_WORDS}


def _feed_item_matches_event(event, item):
    if item.get("feed_type") != event.get("event_type"):
        return False
    when = parse_datetime(event.get("time"))
    published = parse_datetime(item.get("published_at"))
    if when is None or published is None or abs((published - when).total_seconds()) > dt.timedelta(days=2).total_seconds():
        return False
    last_name = _speaker_last_name(event.get("speaker"))
    haystack = (item.get("title", "") + " " + item.get("description", "")).lower()
    if not last_name or not re.search(r"(?<![a-z])" + re.escape(last_name) + r"(?![a-z])", haystack):
        return False
    return True


def _detail_score(event, item):
    tokens = _detail_tokens(event.get("detail"))
    if not tokens:
        return 0
    text = (item.get("title", "") + " " + item.get("description", "")).lower()
    return len(tokens.intersection(re.findall(r"[a-z][a-z'-]{2,}", text)))


def select_feed_item(event, feed_items):
    candidates = [item for item in feed_items if _feed_item_matches_event(event, item)]
    if not candidates:
        return None
    ranked = sorted(candidates, key=lambda item: (
        _detail_score(event, item),
        -abs((parse_datetime(item["published_at"]) - parse_datetime(event["time"])).total_seconds()),
    ), reverse=True)
    if len(candidates) > 1 and _detail_score(event, ranked[0]) == 0:
        return None
    if len(candidates) > 1 and _detail_score(event, ranked[0]) == _detail_score(event, ranked[1]):
        return None
    return ranked[0]


def build_own_news_item(event, article, result, now):
    event_time = parse_datetime(event.get("time"))
    published = parse_datetime(article.get("published_at")) or now
    keyword = str(result.get("keyword") or "").strip()
    summary = "\n\n".join(result["lines"])
    ident = hashlib.sha1(("fed-own:" + article["url"]).encode("utf-8")).hexdigest()[:16]
    return {
        "id": ident, "source": "개미지티피", "category": "연준",
        "title": "", "summary": summary, "article_format": "fed_two_sentence_summary",
        "url": "", "source_url": article["url"],
        "published_at": published.isoformat(),
        "event_time": event_time.isoformat().replace("+00:00", "Z") if event_time else "",
        "received_at": now.isoformat(), "updated_at": now.isoformat(),
        "ai_analyzed_at": result.get("generated_at") or now.isoformat(),
        "tickers": [], "issues": [keyword] if keyword else [],
        "markets": [], "keyword": keyword,
    }


def read_state(path=STATE_PATH):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".fed-own-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def run_scheduled_events(events, now=None, *, on_news=None, state_path=STATE_PATH,
                         feed_fetcher=fetch_feed, article_fetcher=fetch_article,
                         pdf_fetcher=fetch_press_conference_transcript, minutes_fetcher=fetch_minutes, summarizer=summarize):
    """Check the existing Fed schedule; summarize only official source material after its event."""
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    if not isinstance(state.get("events"), dict):
        state["events"] = {}
    if not isinstance(state.get("feed_items"), list):
        state["feed_items"] = []
    if not isinstance(state.get("processed_urls"), list):
        state["processed_urls"] = []
    due = []
    for event in events or []:
        if event.get("event_type") not in {"speech", "testimony", "fomc_press_conference", "fomc_minutes"}:
            continue
        when = parse_datetime(event.get("time"))
        ident = str(event.get("id") or "")
        if not ident or when is None or when > now or now - when > EVENT_MAX_AGE:
            continue
        record = state["events"].get(ident, {})
        if not isinstance(record, dict):
            record = {}
            state["events"][ident] = record
        if record.get("processed_at") or int(record.get("attempts", 0) or 0) >= MAX_AI_ATTEMPTS:
            continue
        last_attempt = parse_datetime(record.get("last_attempt_at"))
        if last_attempt and now - last_attempt < AI_RETRY_INTERVAL:
            continue
        due.append(event)
    if not due:
        return {"status": "skipped", "generated": 0, "reason": "no_due_fed_event"}

    speech_due = any(e.get("event_type") in {"speech", "testimony"} for e in due)
    feed_items = state.get("feed_items") if isinstance(state.get("feed_items"), list) else []
    if speech_due:
        last_check = parse_datetime(state.get("last_feed_check_at"))
        if last_check is None or now - last_check >= POLL_INTERVAL:
            state["last_feed_check_at"] = now.isoformat()
            write_state(state, state_path)
            collected = []
            errors = []
            for feed_type, url in RSS_FEEDS.items():
                try:
                    collected.extend(parse_feed(feed_fetcher(url), feed_type, now))
                except Exception as exc:
                    errors.append(type(exc).__name__)
            if collected:
                feed_items = collected
                state["feed_items"] = feed_items
            if errors:
                state["last_feed_error"] = ",".join(errors)
            else:
                state.pop("last_feed_error", None)
            write_state(state, state_path)

    generated = []
    for event in sorted(due, key=lambda row: row["time"]):
        ident = str(event["id"])
        record = state["events"].setdefault(ident, {"attempts": 0})
        if not isinstance(record, dict):
            record = {"attempts": 0}
            state["events"][ident] = record
        try:
            if event.get("event_type") in {"fomc_press_conference", "fomc_minutes"}:
                last_source_check = parse_datetime(record.get("last_source_check_at"))
                if last_source_check and now - last_source_check < POLL_INTERVAL:
                    continue
                record["last_source_check_at"] = now.isoformat()
                write_state(state, state_path)
                article = minutes_fetcher(event) if event.get("event_type") == "fomc_minutes" else pdf_fetcher(event)
            else:
                last_source_check = parse_datetime(record.get("last_source_check_at"))
                if last_source_check and now - last_source_check < POLL_INTERVAL:
                    continue
                feed_item = select_feed_item(event, feed_items)
                if not feed_item or feed_item["url"] in state["processed_urls"]:
                    continue
                record["last_source_check_at"] = now.isoformat()
                write_state(state, state_path)
                article = article_fetcher(feed_item["url"], fallback_title=feed_item["title"])
                article["published_at"] = feed_item["published_at"]
                # The official RSS item has already matched the scheduled speaker and date.
                if len([x for x in feed_items if _feed_item_matches_event(event, x)]) > 1:
                    if _detail_score(event, {"title": article.get("title", ""), "description": article.get("body", "")}) == 0:
                        continue
            record["attempts"] = int(record.get("attempts", 0) or 0) + 1
            record["last_attempt_at"] = now.isoformat()
            write_state(state, state_path)
            result = summarizer(article)
            item = build_own_news_item(event, article, result, now)
            if item["id"] in state["processed_urls"]:
                record["processed_at"] = now.isoformat()
                write_state(state, state_path)
                continue
            if on_news is not None:
                on_news([item])
            generated.append(item)
            record["processed_at"] = now.isoformat()
            record["source_url"] = article["url"]
            state["processed_urls"] = (state["processed_urls"] + [item["id"]])[-1000:]
            write_state(state, state_path)
            print("[fed-own-news] generated event=%s type=%s model=%s tokens=%s" % (
                ident, event.get("event_type"), result.get("model"),
                (result.get("usage") or {}).get("total_tokens", "n/a")), flush=True)
            # One paid request per calendar-timer invocation.
            break
        except Exception as exc:
            error_text = (str(exc) or type(exc).__name__)[:500]
            record["last_error"] = error_text
            if error_text.startswith("fed_pdf_parser_unavailable"):
                # Missing optional PDF support should not trigger a large download every five minutes.
                record["last_source_check_at"] = (now + dt.timedelta(hours=6)).isoformat()
            write_state(state, state_path)
            print("[fed-own-news] event_error=%s type=%s error=%s" % (
                ident, event.get("event_type"), record["last_error"]), flush=True)
    return {"status": "published" if generated else "skipped", "generated": len(generated)}


def main():
    # One-off, read-only smoke test. Scheduled publishing is called by us_econ_calendar.
    print("TEST=FED_OFFICIAL_SPEECH_SUMMARY MODEL=" + MODEL, flush=True)
    article = fetch_article(TEST_URL)
    print("OFFICIAL_SOURCE=" + article["url"], flush=True)
    print("SOURCE_TITLE=" + article.get("title", ""), flush=True)
    print("BODY_CHARS=%d BODY_SHA256=%s" % (
        len(article["body"]), hashlib.sha256(article["body"].encode("utf-8")).hexdigest()), flush=True)
    print("AI_CALLS_ATTEMPTED=1", flush=True)
    result = summarize(article)
    print("AI_RESULT=" + json.dumps(result, ensure_ascii=False), flush=True)
    print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE SITE_PUBLISH=NONE TIMER_CHANGE=NONE", flush=True)


if __name__ == "__main__":
    main()

