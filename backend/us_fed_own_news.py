"""Independent Fed factual news summarizer; one-off read-only test by default.

No market analysis imports, quotes, R2/DB writes, scheduling or publishing.
The gateway can run this exact file as a standalone Python program.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
TEST_URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm"
SYSTEM_PROMPT = """연준의 공식 원문을 읽고 핵심 사실을 한국어 뉴스 기사체 2문장으로 전달하라.
원문에 있는 수치와 발표 주체, 시점, 전망을 정확하게 보존하라. 전망은 전망으로 표현하라.
핵심 키워드는 "연준" 같은 기관명만 쓰지 말고, 이번 발표의 실제 핵심 사실을 드러내는 구체적인 짧은 명사구 1개로 작성하라. 예: 기준금리 0.25%p 인상. 정해진 단어 사전 없이 원문 내용에 맞게 작성하라.
원문에 없는 사실이나 해석, 시장 상승·하락 원인, 투자 의견은 추가하지 마라.
지정된 JSON 형식으로만 응답하라."""
SCHEMA = {
    "name": "fed_factual_news",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"lines": {"type": "array", "items": {"type": "string"}},
                       "keyword": {"type": "string"}},
        "required": ["lines", "keyword"],
        "additionalProperties": False,
    },
}


def official_url(url):
    p = urllib.parse.urlsplit(url)
    if (p.scheme != "https" or p.netloc != "www.federalreserve.gov"
            or not p.path.startswith("/newsevents/")
            or not p.path.endswith(".htm")):
        raise ValueError("not_fed_official_html")
    return url


class FedArticle(HTMLParser):
    """Read only the official article area, retaining its paragraphs and list items."""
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
                r"(?i)^(for release|for immediate release|for media inquiries|last update|attachment|share this|implementation note issued)", value
            ):
                self.paragraphs.append(value)
            self.item_depth = None
            self.parts = []
        if self.article_depth is not None and depth <= self.article_depth:
            self.article_depth = None
        del self.stack[depth - 1:]


def parse_article(html):
    parser = FedArticle()
    parser.feed(html)
    parser.close()
    body = "\n\n".join(dict.fromkeys(parser.paragraphs))
    # Fail rather than feed a navigation page, missing body, or truncated long article.
    if len(body) < 100:
        raise ValueError("official_article_missing")
    if len(body) > 24000:
        raise ValueError("official_article_needs_long_document_handling")
    return parser.title, body


def fetch_article(url, *, opener=urllib.request.urlopen):
    official_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "gaemiGTP-fed-news/1.0", "Accept": "text/html"})
    with opener(req, timeout=30) as response:
        official_url(response.geturl())
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("official_response_too_large")
    title, body = parse_article(raw.decode("utf-8", errors="replace"))
    return {"url": url, "title": title, "body": body}


def sentence_parts(value):
    """Split a sentence string at sentence-ending punctuation, not decimal points."""
    if not isinstance(value, str):
        return []
    return [part.strip() for part in re.split(r"(?<=[.!?])\\s+(?=[가-힣A-Z(])", value.strip()) if part.strip()]


def normalize(result):
    if not isinstance(result, dict):
        raise ValueError("invalid_summary")
    raw_lines = result.get("lines")
    if isinstance(raw_lines, str):
        raw_lines = [raw_lines]
    if not isinstance(raw_lines, list) or not raw_lines or not all(isinstance(x, str) and x.strip() for x in raw_lines):
        raise ValueError("invalid_summary_lines")
    # Some model responses put two valid sentences in one array item.
    # Split those sentences instead of rejecting the whole factual summary.
    lines = []
    for value in raw_lines:
        lines.extend(sentence_parts(value))
    if len(lines) != 2:
        raise ValueError("invalid_summary_lines")
    keyword = result.get("keyword")
    # A missing or broad keyword never discards a valid summary. No lexical whitelist or title match.
    return {"lines": lines,
            "keyword": keyword.strip().lstrip("#").strip() if isinstance(keyword, str) else ""}


def summarize(article, *, api_key=None, opener=urllib.request.urlopen):
    official_url(article["url"])
    body = article["body"]
    if not isinstance(body, str) or not 100 <= len(body) <= 24000:
        raise ValueError("invalid_official_body")
    key = api_key or os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("groq_key_missing")
    payload = {
        "model": MODEL, "temperature": 0.2, "max_completion_tokens": 1500,
        "reasoning_effort": "low",
        "response_format": {"type": "json_schema", "json_schema": SCHEMA},
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": "공식 출처: " + article["url"] +
                      "\n제목: " + article.get("title", "") + "\n원문:\n" + body}],
    }
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 # Match the exact known-good request header used by the existing 20B market AI.
                 "User-Agent": "gaemiGTP-market-ai/1.0"},
        method="POST")
    try:
        with opener(req, timeout=60) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        # Capture the provider error message without logging request headers or the API key.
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
        # Log only the model's response body (never request headers or credentials) for diagnosis.
        diagnostic = json.dumps(parsed, ensure_ascii=False)[:3000]
        raise RuntimeError(str(exc) + ": " + diagnostic) from None
    result.update(source_url=article["url"], source_title=article.get("title", ""),
                  generated_at=dt.datetime.now(dt.timezone.utc).isoformat(),
                  model=data.get("model") or MODEL, usage=data.get("usage") or {})
    return result


def main():
    # Fixed official release for the 2026-12-10 KST test; no automatic timer or writes.
    print("TEST=FED_OFFICIAL_FACTUAL_SUMMARY MODEL=" + MODEL, flush=True)
    article = fetch_article(TEST_URL)
    print("OFFICIAL_SOURCE=" + article["url"], flush=True)
    print("BODY_CHARS=" + str(len(article["body"])), flush=True)
    print("OFFICIAL_BODY=" + json.dumps(article["body"], ensure_ascii=False), flush=True)
    print("AI_CALLS_ATTEMPTED=1", flush=True)
    result = summarize(article)
    print("AI_RESULT=" + json.dumps(result, ensure_ascii=False), flush=True)
    print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE SITE_PUBLISH=NONE TIMER_CHANGE=NONE", flush=True)


if __name__ == "__main__":
    main()
