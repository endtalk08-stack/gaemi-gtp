"""Read-only: AI timer next run and that the deployed job loads the approved prompt."""
import subprocess, sys
sys.path.insert(0, "/opt/gaemigtp-news/app"); sys.dont_write_bytecode = True
out = subprocess.run(["systemctl", "show", "gaemigtp-us-news-ai.timer", "-p", "ActiveState", "-p", "UnitFileState",
                      "-p", "NextElapseUSecRealtime"], capture_output=True, text=True).stdout
print("TIMER", out.replace("\n", " | "))
from backend import us_news_ai_daily as job
print("PROMPT_ONE_KEYWORD", "keywords는 정확히 1개" in job.SYSTEM_PROMPT, "SCHEMA", job.RESPONSE_SCHEMA["schema"]["required"])
