"""Read-only: server copies of the remaining original AI files + news service unit text."""
import base64, gzip, json, subprocess
files = ["backend/services/us_top20_rotation.py", "ops/staged_ai_issue_display_adapter.py",
         "backend/services/r2_news_uploader.py"]
import os
out = {f: (open("/opt/gaemigtp-news/app/" + f, encoding="utf-8").read() if os.path.exists("/opt/gaemigtp-news/app/" + f) else "MISSING") for f in files}
out["adapter_search"] = subprocess.run(["bash", "-c", "find /opt/gaemigtp-news -name 'staged_ai_issue_display_adapter*' -not -path '*/venv/*' 2>/dev/null"], capture_output=True, text=True).stdout
out["unit"] = subprocess.run(["systemctl", "cat", "gaemigtp-news.service"], capture_output=True, text=True).stdout
print("B64START"); print(base64.b64encode(gzip.compress(json.dumps(out, ensure_ascii=False).encode())).decode()); print("B64END")
