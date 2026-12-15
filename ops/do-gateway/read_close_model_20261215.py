#!/usr/bin/env python3
"""Read-only: what the October close files did and which model they named."""
import subprocess
def sh(cmd):
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()
B = "/opt/gaemigtp-news/app/backend"
for f in ["services/us_market_close.py", "services/us_market_close_runtime.py", "services/us_market_close_brief.py", "services/us_market_close_news.py", "us_market_close_job.py"]:
    print("S| ==== " + f)
    print(sh(f"head -12 {B}/{f}"))
    print("S| MODEL/URL lines:\n" + sh(f"grep -nE 'gpt-oss|model|MODEL|groq|neon|DATABASE_URL|r2|R2' {B}/{f} | head -12"))
