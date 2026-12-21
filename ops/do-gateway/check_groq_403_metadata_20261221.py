"""Diagnose a Groq model metadata 403; no API completions or credential output."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.groq.com/openai/v1/models"
KEY = os.environ.get("GROQ_API_KEY", "").strip()
MODELS = ("openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def read(name, model=None, ua=None):
    path = BASE if model is None else BASE + "/" + urllib.parse.quote(model, safe="")
    headers = {"Authorization": "Bearer " + KEY, "Accept": "application/json"}
    if ua:
        headers["User-Agent"] = ua
    req = urllib.request.Request(path, headers=headers, method="GET")
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=12) as response:
            data = json.load(response)
            ids = {r.get("id") for r in data.get("data", []) if isinstance(r, dict)}
            return {"check": name, "status": response.status, "model": data.get("id"),
                    "listed": {m: m in ids for m in MODELS} if model is None else None}
    except urllib.error.HTTPError as e:
        body = e.read(3072).decode("utf-8", errors="replace")
        ctype = e.headers.get_content_type()
        out = {"check": name, "status": e.code, "content_type": ctype,
               "server": re.sub(r"[^a-zA-Z0-9 _./-]", "", e.headers.get("Server", ""))[:80],
               "edge_id_present": bool(e.headers.get("cf-ray"))}
        try:
            err = json.loads(body).get("error", {})
            # Metadata only: never print opaque fields or returned body.
            for k in ("type", "code"):
                if isinstance(err.get(k), str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,90}", err[k]):
                    out[k] = err[k]
            msg = str(err.get("message", "")).lower()
            out["org_model_permission"] = "model" in msg and ("org" in msg or "project" in msg) and ("permission" in msg or "enable" in msg or "restricted" in msg)
            out["key_invalid_hint"] = "api key" in msg and ("invalid" in msg or "expired" in msg)
        except (ValueError, TypeError, AttributeError):
            out["edge_block_code"] = next(iter(re.findall(r"\\b(?:error code:?\\s*|error\\s+)(10[0-9]{2})\\b", body, re.I)), None)
            out["plain_forbidden"] = body.strip().lower() == "forbidden"
            out["challenge"] = e.headers.get("cf-mitigated", "") == "challenge" or "cf-chl-" in body
            out["body_kind"] = "html" if "<html" in body.lower() or "<!doctype html" in body.lower() else "other"
        return out
    except (OSError, ValueError) as e:
        return {"check": name, "error": type(e).__name__}

if not KEY:
    print("GROQ_403_DIAG=" + json.dumps({"key_configured": False}), flush=True)
else:
    original = read("list_default")
    print("GROQ_403_DIAG=" + json.dumps(original), flush=True)
    if not original.get("challenge"):
        for check, model in (("list_app_header", None), ("market_20b_metadata", MODELS[0]), ("candidate_120b_metadata", MODELS[1])):
            result = read(check, model, "gaemiGTP-market-ai/1.0")
            print("GROQ_403_DIAG=" + json.dumps(result), flush=True)
            if result.get("challenge"):
                break
