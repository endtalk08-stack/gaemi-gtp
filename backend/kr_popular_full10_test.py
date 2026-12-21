"""One-shot private test: every stock in the pinned Korean top ten, at most once."""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
MODEL = "openai/gpt-oss-120b"
RANK_KEY = "private/broadcast-popular/kr.json"
PREVIEW_KEY = "private/broadcast-popular/kr-why-full-top10-20261221.json"
ETF = re.compile(r"^(?:KODEX|TIGER|ACE|RISE|SOL|PLUS|HANARO|KIWOOM|1Q|WON|TIME|KoAct|FOCUS|마이티|파워|히어로즈|에셋플러스|트러스톤)\s|ETF|ETN|인버스|레버리지", re.I)
UP = re.compile(r"상승|급등|올랐|반등|강세|상한가")
DOWN = re.compile(r"하락|급락|내렸|약세|하한가|떨어")
SIGNAL_ONLY = re.compile(r"^(?:\[[^\]]+\]\s*)?(?:주가\s*)?(?:강세|약세|상승|하락|급등|급락|상한가|하한가|신고가)[.!?]?$")
PROMPT = """기사에 근거해 이 종목이 오늘 왜 올랐는지 또는 왜 하락했는지 두 문장으로 써. 핵심 키워드 하나와 근거가 된 원문을 함께 적어. 이유를 확인할 수 없으면 패스해."""
SCHEMA = {"name": "kr_popular_stock_preview", "strict": True, "schema": {
    "type": "object", "additionalProperties": False,
    "required": ["kind", "headline_keyword", "lines", "source_id", "evidence"],
    "properties": {"kind": {"type": "string", "enum": ["why", "skip"]},
                   "headline_keyword": {"type": "string"}, "lines": {"type": "array", "items": {"type": "string"}},
                   "source_id": {"type": "integer"}, "evidence": {"type": "string"}}}}


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", str(value or ""))).split())


def stamp(value):
    from email.utils import parsedate_to_datetime
    try:
        ts = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        try:
            ts = parsedate_to_datetime(str(value))
        except (ValueError, TypeError, OverflowError):
            return None
    return ts.astimezone(KST) if ts and ts.tzinfo else None


def rank10(data, now):
    observed = stamp(data.get("rank_as_of")) if isinstance(data, dict) else None
    if (not observed or data.get("ok") is not True or data.get("market") != "kr"
            or observed.date() != now.date() or not -30 <= (now - observed).total_seconds() <= 180):
        raise ValueError("ranking_unavailable_or_stale")
    selected = {}
    for row in data.get("items", []):
        pos, rate, name = row.get("rank"), row.get("change_pct"), clean(row.get("name"))
        if type(pos) is not int or not 1 <= pos <= 10:
            continue
        if pos in selected or not name or type(rate) not in (int, float) or not math.isfinite(rate):
            raise ValueError("invalid_top10")
        selected[pos] = {"rank": pos, "name": name, "direction": "상승" if rate > 0 else "하락" if rate < 0 else "보합"}
    if sorted(selected) != list(range(1, 11)):
        raise ValueError("incomplete_top10")
    return observed, [selected[n] for n in range(1, 11)]


def collect_existing(name, now, fetch, normalise, merge):
    """Same collector used by the former US stock worker; only the market differs."""
    raw = fetch(name, market="한국", limit=50, raise_on_error=True) or []
    fresh = [item for item in (normalise(row, now) for row in raw) if item]
    return merge([], fresh, now)


def sources(rows, now):
    """Newest five from the recent pool; no new title, event-word or 08:00 filters."""
    since = now - dt.timedelta(hours=24)
    valid = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = clean(row.get("title"))
        desc = clean(row.get("description"))
        when = stamp(row.get("published_at") or row.get("pubDate"))
        url = str(row.get("url") or row.get("originallink") or row.get("link") or "").strip()
        if title and when and since <= when <= now + dt.timedelta(minutes=5) and url.startswith(("https://", "http://")):
            valid.append((when, title, desc, url))
    result, seen = [], set()
    for when, title, desc, url in sorted(valid, key=lambda x: x[0], reverse=True):
        if url in seen:
            continue
        seen.add(url)
        result.append({"id":len(result)+1, "title":title, "body":desc[:1200],
                       "at":when.isoformat(timespec="seconds"), "kind":"보도", "url":url})
        if len(result) == 5:
            break
    return result


def validate(result, stock, articles):
    if not isinstance(result, dict) or result.get("kind") not in {"why", "skip"}:
        return "bad_shape", None
    kind = result["kind"]
    if kind == "skip":
        return "model_skip", None
    keyword = clean(result.get("headline_keyword"))
    lines = result.get("lines")
    idx, evidence = result.get("source_id"), clean(result.get("evidence"))
    if (not 2 <= len(keyword.split()) <= 5 or len(keyword) > 40 or keyword.startswith("#")
            or SIGNAL_ONLY.fullmatch(keyword) or not isinstance(lines, list) or len(lines) != 2):
        return "bad_keyword_or_shape", None
    if not all(isinstance(s, str) and re.search(r"다[.!?]?\s*$", s) and 8 <= len(s) <= 180 for s in lines):
        return "bad_tone_or_shape", None
    if not clean(lines[0]).startswith(stock["name"]):
        return "bad_subject", None
    if type(idx) is not int or not 1 <= idx <= len(articles) or not 5 <= len(evidence) <= 250:
        return "missing_source", None
    source = articles[idx-1]
    if not any(evidence in text for text in (source["title"], source["body"])):
        return "ungrounded_quote", None
    sign_words = UP if stock["direction"] == "상승" else DOWN
    if not sign_words.search(lines[0]):
        return "wrong_direction", None
    label = "왜 올랐을까?" if stock["direction"] == "상승" else "왜 하락했을까?"
    return kind, {"name":stock["name"], "label":label, "keyword":keyword, "lines":[clean(s) for s in lines],
                  "source":{"title": source["title"], "url": source["url"], "at":source["at"]}}


def call_groq(stock, articles):
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("groq_key_missing")
    context = {"name": stock["name"], "direction": stock["direction"],
               "sources": [{k:v for k,v in a.items() if k not in ("url","body_enriched")} for a in articles]}
    payload = {"model": MODEL, "temperature": 0.2, "reasoning_effort": "low", "max_completion_tokens": 900,
               "response_format": {"type": "json_schema", "json_schema": SCHEMA},
               "messages": [{"role":"system","content":PROMPT}, {"role":"user","content":json.dumps(context,ensure_ascii=False)}]}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload,ensure_ascii=False).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    try:
        with urllib.request.urlopen(req, timeout=40) as response:
            out = json.load(response)
            remaining = response.headers.get("x-ratelimit-remaining-requests", "")
    except urllib.error.HTTPError as exc:
        raise RuntimeError("groq_http_" + str(exc.code)) from None
    choice = out["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise RuntimeError("groq_incomplete")
    return json.loads(choice["message"]["content"]), {"model":out.get("model"), "tokens":(out.get("usage") or {}).get("total_tokens"),
        "remaining_requests":int(remaining) if remaining.isdecimal() else None}


def run(data, now, collect, groq=call_groq, *, wait=time.sleep, tick=time.monotonic,
        clock=lambda: dt.datetime.now(KST), enrich=lambda a: a, save=lambda obj: None,
        resume=None, gap=300):
    """Freeze the ranked ten and test them in order. A quota error stops the run."""
    pending = {"waiting", "waiting_for_five_minute_spacing", "waiting_for_quick_test_spacing"}
    calls, last_call, stopped = 0, None, None
    if resume is None:
        observed, ranked = rank10(data, now)
        rows = [{"rank":s["rank"],"name":s["name"],"direction":s["direction"],"status":"waiting"} for s in ranked]
    else:
        rows = resume["rows"]
        if (resume.get("mode") != "private_full_top10"
                or [r.get("rank") for r in rows] != list(range(1,11))
                or any(r.get("called_at") and r.get("status") in pending for r in rows)):
            raise ValueError("unsafe_resume")
        observed, now = stamp(resume["rank_as_of"]), stamp(resume["started_at"])
        calls = int(resume["model_calls"])
        timestamps = [stamp(r["called_at"]) for r in rows if r.get("called_at")]
        if calls != len(timestamps) or not 0 <= calls <= 10:
            raise ValueError("invalid_call_checkpoint")
        if resume.get("completed"):
            return resume
        stopped = resume.get("stopped")
        ranked = [{k:r[k] for k in ("rank","name","direction")} for r in rows]
        if timestamps:
            last_call = tick() - max(0,(clock()-max(timestamps)).total_seconds())
    def report(done=False):
        obj = {"ok":True,"mode":"private_full_top10","completed":done,"rank_as_of":observed.isoformat(),
               "started_at":now.isoformat(),"updated_at":clock().isoformat(),"collector":"legacy_fetch_stock_news_kr",
               "model_calls":calls,"stopped":stopped,"rows":rows}
        save(obj)
        return obj

    report()
    for stock, row in zip(ranked,rows):
        if row["status"] not in pending:
            continue
        if stopped:
            row["status"] = "not_called_after_provider_stop"
            continue
        if ETF.search(stock["name"]):
            row["status"] = "etf_not_in_pilot"
            report()
            continue
        if stock["direction"] == "보합":
            row["status"] = "flat"
            report()
            continue
        try:
            mark = clock()
            fetched = collect(stock, mark)
            row["collected_24h"] = len(fetched)
            papers = sources(fetched, mark)
        except Exception as exc:
            row["status"] = "collect_error_" + type(exc).__name__
            report()
            continue
        row["sources"] = len(papers)
        if not papers:
            row["status"] = "no_collected_news"
            report()
            continue
        if last_call is not None:
            remaining = max(0, gap - (tick() - last_call))
            if remaining:
                row["status"] = "waiting_for_quick_test_spacing" if gap < 300 else "waiting_for_five_minute_spacing"
                report()
                wait(remaining)
        papers = enrich(papers)
        row["body_count"] = sum(bool(p.get("body_enriched")) for p in papers)
        last_call = tick()
        calls += 1
        row["called_at"] = clock().isoformat()
        row["status"] = "request_started_do_not_repeat"
        report()
        try:
            result, usage = groq(stock,papers)
            row["usage"] = usage
            row["model_decision"] = result.get("kind") if isinstance(result,dict) else None
            row["status"], preview = validate(result,stock,papers)
            if preview:
                row["preview"] = preview
        except Exception as exc:
            msg = str(exc)
            row["status"] = msg if re.fullmatch(r"(?:groq_http_\d{3}|groq_key_missing|groq_incomplete)",msg) else "model_error_" + type(exc).__name__
            if row["status"] in ("groq_http_429","groq_http_401","groq_http_403","groq_key_missing"):
                stopped = row["status"]
        report()
    return report(done=True)


def storage_environment():
    """Use this project’s existing R2 credential file only if the worker can already read it."""
    fields = {"R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"}
    if all(os.environ.get(k) for k in fields):
        return
    config = Path("/var/lib/gaemigtp-news/r2.env")
    if config.is_symlink() or not config.is_file():
        raise RuntimeError("r2_env_unavailable")
    for line in config.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and key.strip() in fields and not os.environ.get(key.strip()):
            os.environ[key.strip()] = value.strip().strip("'\"")
    if not all(os.environ.get(k) for k in fields):
        raise RuntimeError("r2_env_unavailable")


def private_upload(report):
    """Write only the approved private preview key, never an article-feed key."""
    from backend.services import r2_news_uploader as uploader
    import requests
    account = str(uploader.ACCOUNT_ID)
    if not re.fullmatch(r"[a-f0-9]{32}", account) or uploader.BUCKET != "gaemigtp-news-data":
        raise ValueError("unexpected_private_bucket")
    key, secret = os.environ["R2_ACCESS_KEY_ID"], os.environ["R2_SECRET_ACCESS_KEY"]
    body = json.dumps(report, ensure_ascii=False, separators=(",",":")).encode("utf-8")
    if len(body) > 20_000:
        raise ValueError("preview_size")
    digest = hashlib.sha256(body).hexdigest()
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    day = timestamp[:8]
    uri = f"/{uploader.BUCKET}/{PREVIEW_KEY}"
    host = f"{account}.r2.cloudflarestorage.com"
    headers = {"content-type":"application/json","host":host,"x-amz-content-sha256":digest,"x-amz-date":timestamp}
    signed = ";".join(headers)
    canon = "\n".join(("PUT",uri,"","".join(f"{k}:{v}\n" for k,v in headers.items()),signed,digest))
    scope = f"{day}/auto/s3/aws4_request"
    message = "\n".join(("AWS4-HMAC-SHA256",timestamp,scope,hashlib.sha256(canon.encode()).hexdigest()))
    signing = ("AWS4" + secret).encode()
    for part in (day,"auto","s3","aws4_request"):
        signing = uploader._sign(signing,part)
    signature = uploader._sign(signing,message).hex()
    headers["Authorization"] = f"AWS4-HMAC-SHA256 Credential={key}/{scope}, SignedHeaders={signed}, Signature={signature}"
    response = requests.put(f"https://{host}{uri}",data=body,headers=headers,allow_redirects=False,timeout=10)
    if not 200 <= response.status_code <= 299:
        raise RuntimeError("preview_write_failed")


def main():
    app = Path("/opt/gaemigtp-news/app")
    sys.path.insert(0, str(app))
    from backend.services.news_feed import fetch_stock_news
    from backend.us_news_shared import merge_news, news_item, read_r2_json
    from backend.services.news_detail import read_selected_article_details
    try:
        storage_environment()
        now = dt.datetime.now(KST)
        checkpoint = read_r2_json(PREVIEW_KEY)
        if not str(checkpoint.get("started_at", "")).startswith("2026-12-21T13:50:28"):
            raise ValueError("unexpected_resume_session")
        if (not checkpoint.get("completed") and
                not any(r.get("status") == "waiting_for_five_minute_spacing" for r in checkpoint.get("rows", []))):
            raise ValueError("expected_five_minute_pause")
        def collect(stock, mark):
            return collect_existing(stock["name"], mark, fetch_stock_news, news_item, merge_news)
        def enrich(papers):
            # The market-close worker also uses this bounded source reader. Do
            # not resolve more than five articles or any links in article text.
            news = [paper for paper in papers if paper["kind"] == "보도"]
            try:
                details = read_selected_article_details(news, limit=len(news), with_sources=True, skip_links=True) if news else []
                for paper, detail in zip(news, details):
                    excerpt = clean(detail.get("text")) if isinstance(detail, dict) else ""
                    if len(excerpt) >= 300:
                        paper["body"] = excerpt[:1200]
                        paper["body_enriched"] = True
            except Exception:
                pass
            return papers
        out = run(None, now, collect, enrich=enrich, save=private_upload, resume=checkpoint, gap=45)
        summary = {"stored":True,"rank_as_of":out["rank_as_of"],"model_calls":out["model_calls"],
                   "status_by_rank":{r["rank"]:r["status"] for r in out["rows"]}}
    except Exception as exc:
        summary = {"stored":False,"error":type(exc).__name__}
        if str(exc) in {"r2_env_unavailable","ranking_unavailable_or_stale","preview_write_failed"}:
            summary["detail"] = str(exc)
    print("KR_WHY_FULL10=" + json.dumps(summary,ensure_ascii=False),flush=True)
    return 0 if summary["stored"] else 1

if __name__ == "__main__":
    raise SystemExit(main())


