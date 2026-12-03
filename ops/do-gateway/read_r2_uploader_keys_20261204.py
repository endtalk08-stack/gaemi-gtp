"""Read-only: which object keys the deployed R2 news uploader accepts (no secrets printed)."""
import re
from pathlib import Path
p = Path("/opt/gaemigtp-news/app/backend/services/r2_news_uploader.py")
src = p.read_text(encoding="utf-8")
for i, line in enumerate(src.splitlines(), 1):
    if re.search(r"news/|ALLOW|allow|startswith|fullmatch|object_key|KEY", line) and not re.search(r"SECRET|ACCESS_KEY_ID|getenv", line):
        print("L%d %s" % (i, line.rstrip()[:160]))
