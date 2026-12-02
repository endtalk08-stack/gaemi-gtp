#!/usr/bin/env python3
"""Read-only inspection of the installed R2 uploader interface; no secrets printed."""
import importlib
import inspect
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, "/opt/gaemigtp-news/app")
module = importlib.import_module("backend.services.r2_news_uploader")
print("R2_MODULE_FILE=" + str(getattr(module, "__file__", "")))
print("R2_PUBLIC_FUNCTIONS=" + ",".join(name for name in dir(module) if not name.startswith("_") and callable(getattr(module, name, None))))
try:
    source = inspect.getsource(module)
    print("R2_MODULE_SOURCE_BEGIN")
    print(source[:12000])
    print("R2_MODULE_SOURCE_END")
except Exception as exc:
    print("R2_MODULE_SOURCE_ERROR=" + type(exc).__name__)
for path in (Path("/etc/gaemigtp/news-worker.env"), Path("/var/lib/gaemigtp-news/r2.env")):
    try:
        names=[]
        for line in path.read_text(encoding="utf-8").splitlines():
            m=re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=",line)
            if m and ("R2" in m.group(1).upper() or "CLOUDFLARE" in m.group(1).upper()):
                names.append(m.group(1))
        print("ENV_KEY_NAMES_" + path.name + "=" + ",".join(sorted(set(names))))
    except Exception:
        print("ENV_KEY_NAMES_" + path.name + "=unavailable")
