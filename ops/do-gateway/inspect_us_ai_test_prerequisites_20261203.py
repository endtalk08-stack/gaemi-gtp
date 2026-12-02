#!/usr/bin/env python3
"""Read-only prerequisite check before a one-stock US AI news test."""
from __future__ import annotations
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

APP = Path("/opt/gaemigtp-news/app")
ENV_PATHS = (Path("/etc/gaemigtp/news-worker.env"), Path("/var/lib/gaemigtp-news/r2.env"))
KEY_NAMES = ("GROQ_API_KEY", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
MODULES = ("backend.services.r2_news_uploader", "backend.r2_news_uploader")

def env_keys():
    found = set()
    for path in ENV_PATHS:
        try:
            if path.is_symlink() or not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.removeprefix("export ").strip()
                value = value.strip().strip("'").strip('"')
                if key in KEY_NAMES and value:
                    found.add(key)
        except (OSError, UnicodeError):
            pass
    return found

def active(unit):
    try:
        return subprocess.run(["systemctl", "is-active", unit], capture_output=True,
                              text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:
        return "unknown"

def main():
    sys.path.insert(0, str(APP))
    print("APP_ROOT_EXISTS=" + str(APP.is_dir()))
    deployed = APP / "backend/us_news_ai_daily.py"
    print("AI_MODULE_EXISTS=" + str(deployed.is_file()))
    if deployed.is_file():
        source = deployed.read_text(encoding="utf-8")
        print("AI_MODULE_HAS_NEW_STORIES_SCHEMA=" + str('"stories"' in source and '"company_profile"' in source))
    for name in MODULES:
        try:
            spec = importlib.util.find_spec(name)
            print("R2_UPLOADER_" + name.replace(".", "_").upper() + "=" + str(bool(spec)))
        except (ImportError, ModuleNotFoundError, ValueError):
            print("R2_UPLOADER_" + name.replace(".", "_").upper() + "=False")
    keys = env_keys()
    for name in KEY_NAMES:
        print(name + "=" + ("SET" if name in keys or os.environ.get(name) else "MISSING"))
    print("AI_SERVICE=" + active("gaemigtp-us-news-ai.service"))
    print("AI_TIMER=" + active("gaemigtp-us-news-ai.timer"))
    state = Path("/var/lib/gaemigtp-news/us-news-ai-state.json")
    try:
        saved = json.loads(state.read_text(encoding="utf-8"))
        print("AI_STATE_LAST_DAY=" + str(saved.get("last_day") or "none"))
        print("AI_STATE_PROFILE_COUNT=" + str(len(saved.get("profiles") or {})))
    except Exception:
        print("AI_STATE=unreadable_or_missing")
    ranking = Path("/var/lib/gaemigtp-news/kiwoom-us-top20-news.json")
    try:
        data = json.loads(ranking.read_text(encoding="utf-8"))
        items = data.get("items") or []
        print("LOCAL_TOP20_COUNT=" + str(len(items)))
        print("LOCAL_TOP20_SYMBOLS=" + ",".join(str(x.get("symbol") or "") for x in items[:20] if isinstance(x, dict)))
    except Exception as exc:
        print("LOCAL_TOP20=unavailable_" + type(exc).__name__)
    request = urllib.request.Request(
        "https://gaemigtp-main.pages.dev/news/ai/us/top20",
        headers={"Cache-Control": "no-cache", "User-Agent": "gaemiGTP-readonly-prerequisite-check/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.load(response)
            items = payload.get("items") or []
            print("PAGES_AI_TOP20_HTTP=" + str(response.status))
            print("PAGES_AI_TOP20_COUNT=" + str(len(items)))
            print("PAGES_AI_TOP20_SYMBOLS=" + ",".join(str(x.get("symbol") or "") for x in items if isinstance(x, dict)))
    except Exception as exc:
        print("PAGES_AI_TOP20=unavailable_" + type(exc).__name__)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
