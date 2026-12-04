"""Read-only: print the deployed original AI files (news_r2_ai, staged_daily_groq_issues, news_worker) for comparison."""
import base64, gzip, json
files = ["backend/services/news_r2_ai.py", "ops/staged_daily_groq_issues.py", "backend/news_worker.py"]
out = {f: open("/opt/gaemigtp-news/app/" + f, encoding="utf-8").read() for f in files}
print("B64START"); print(base64.b64encode(gzip.compress(json.dumps(out, ensure_ascii=False).encode())).decode()); print("B64END")
