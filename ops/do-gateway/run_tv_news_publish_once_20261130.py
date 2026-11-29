"""Run the deployed TradingView collector once now (16 list requests) and publish the widget feed."""
import os, re, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
for f in ("/var/lib/gaemigtp-news/r2.env", "/var/lib/gaemigtp-news/translate.env"):
    for l in open(f):
        m = re.match(r"^([A-Z0-9_]+)=(.*)$", l.strip())
        if m and not os.environ.get(m.group(1)):
            os.environ[m.group(1)] = m.group(2).strip().strip('"')
from backend import tv_news_collect
print("RESULT", tv_news_collect.run(force=True))
