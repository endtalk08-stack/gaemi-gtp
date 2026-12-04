"""One run of the logo lookup (TradingView logoid once per ticker -> R2 news/ai/us/LOGOS.json)."""
import subprocess
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-m", "backend.us_stock_logos"], cwd="/opt/gaemigtp-news/app",
                   capture_output=True, text=True, timeout=240)
print("RC", r.returncode); print(r.stdout[-3000:]); print(r.stderr[-2000:])
