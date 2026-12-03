"""Read-only: print upload_file body checks (lines 96-130) of the deployed uploader, no secrets."""
from pathlib import Path
lines = Path("/opt/gaemigtp-news/app/backend/services/r2_news_uploader.py").read_text(encoding="utf-8").splitlines()
for i in range(95, min(130, len(lines))):
    if "SECRET" in lines[i] or "ACCESS_KEY" in lines[i]:
        continue
    print("L%d %s" % (i + 1, lines[i][:170]))
import json
d = json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text(encoding="utf-8"))
print("TOPKEYS", sorted(d) if isinstance(d, dict) else type(d).__name__)
items = d.get("items") if isinstance(d, dict) else d
print("COUNT", len(items), "FIRST", json.dumps(items[:3], ensure_ascii=False))
print("META", {k: d[k] for k in d if k != "items"} if isinstance(d, dict) else "")
