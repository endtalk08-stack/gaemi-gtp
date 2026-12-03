#!/usr/bin/env python3
"""Read-only Google Translation credential and connectivity check; never prints key material."""
import os
import re
import sys

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.us_macro_news import translate_google

def read_env_value(path, name):
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                match = re.match(r"^\\s*(?:export\\s+)?"+re.escape(name)+r"\\s*=\\s*(.*?)\\s*$", line)
                if match:
                    value = match.group(1)
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                        value = value[1:-1]
                    return value
    except OSError:
        return None
    return None

key_name = "GOOGLE_TRANSLATE_API_KEY"
paths = ["/etc/gaemigtp/news-worker.env", "/var/lib/gaemigtp-news/translate.env"]
candidates = []
for path in paths:
    value = read_env_value(path, key_name)
    print("GOOGLE_KEY_IN_"+path.replace("/", "_").replace(".", "_")+"="+("present" if value else "missing_or_unreadable"))
    if value:
        candidates.append((path, value))
if os.environ.get(key_name):
    candidates.insert(0, ("gateway_environment", os.environ[key_name]))
if not candidates:
    print("GOOGLE_TRANSLATION_TEST=not_run_no_key")
    raise SystemExit(0)

seen = set()
for path, value in candidates:
    if value in seen:
        continue
    seen.add(value)
    try:
        result = translate_google(["market"], api_key=value)
        print("GOOGLE_TRANSLATION_TEST=success source="+path+" response_nonempty="+str(bool(result and result[0])).lower())
        raise SystemExit(0)
    except Exception as exc:
        message = str(exc).split(":", 1)[0][:120]
        print("GOOGLE_TRANSLATION_TEST=failed source="+path+" error="+message)
print("GOOGLE_TRANSLATION_TEST=failed_all_candidates")
