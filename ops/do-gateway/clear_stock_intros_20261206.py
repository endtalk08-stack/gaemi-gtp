#!/usr/bin/env python3
"""One-off (owner 2026-12-06): clear the saved company intros (해요체) so the next analysis writes 뉴스체 ones. Backs up the state file first."""

import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
import datetime as dt, json, shutil
from backend import us_news_ai_daily as job
state = job.read_state()
profiles = state.get("profiles") or {}
print("PROFILES_BEFORE=%d" % len(profiles))
for symbol in list(profiles)[:3]:
    print("  SAMPLE %s: %s" % (symbol, profiles[symbol]))
shutil.copy2(job.STATE_PATH, str(job.STATE_PATH) + ".bak-profiles-20261206")
state["profiles"] = {}
job.write_state(state)
count = job.publish_profiles({}, job.read_manual_intros(), dt.datetime.now(dt.timezone.utc))
print("PROFILES_AFTER=%d PUBLISHED=%d" % (len(job.read_state().get("profiles") or {}), count))
