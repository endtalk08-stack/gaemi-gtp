"""Read-only: print the deployed news_feed.py so it can be compared with main."""
import base64, gzip
data = open("/opt/gaemigtp-news/app/backend/services/news_feed.py", "rb").read()
print("B64START"); print(base64.b64encode(gzip.compress(data)).decode()); print("B64END")
