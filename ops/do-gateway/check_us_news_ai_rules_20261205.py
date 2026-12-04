"""Read-only check after deploy: settings loaded, no AI call."""
import json, sys, subprocess
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
print("model", job.MODEL, "articles", job.MAX_ARTICLES, job.BODY_CHARS, job.TOTAL_CHARS)
print("confidence_in_prompt", "confidence" in job.SYSTEM_PROMPT + json.dumps(job.RESPONSE_SCHEMA))
print("required", job.RESPONSE_SCHEMA["schema"]["required"])
print("ai_due_now", job.ai_due(), "last_day", job.read_state().get("last_day"))
print(subprocess.run(["systemctl", "list-timers", "--no-pager", "gaemigtp-us-news-ai.timer"],
                     capture_output=True, text=True).stdout.splitlines()[1])
r = subprocess.run(["journalctl", "--no-pager", "-u", "gaemigtp-us-news-ai.service", "-n", "400"],
                   capture_output=True, text=True).stdout.splitlines()
print("\n".join(l for l in r if "done stocks" in l or "Finished" in l or "Failed" in l)[-600:])
