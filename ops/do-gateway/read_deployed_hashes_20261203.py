"""Read-only: hashes of the files deployed today, any deploy backups next to them, and their times."""
import glob, hashlib, os, datetime as dt
files = {"backend/us_news_ai_daily.py": "/opt/gaemigtp-news/app/backend/us_news_ai_daily.py",
         "backend/data/us/stock_move_analysis_prompt.json": "/opt/gaemigtp-news/app/backend/data/us/stock_move_analysis_prompt.json",
         "ops/systemd/gaemigtp-us-news-ai.timer": "/etc/systemd/system/gaemigtp-us-news-ai.timer"}
for name, path in files.items():
    try:
        data = open(path, "rb").read()
        print("FILE", name, hashlib.sha256(data).hexdigest()[:16], dt.datetime.fromtimestamp(os.stat(path).st_mtime, dt.timezone.utc).strftime("%m-%d %H:%M"))
    except OSError as exc:
        print("FILE", name, "ERR", exc)
    for b in sorted(glob.glob(path + "*")) + sorted(glob.glob(os.path.dirname(path) + "/.*" + os.path.basename(path) + "*")):
        if b != path:
            print("  BACKUP", b, dt.datetime.fromtimestamp(os.stat(b).st_mtime, dt.timezone.utc).strftime("%m-%d %H:%M"))
for b in sorted(glob.glob("/var/lib/gaemigtp-news/deploy-backups/**/*us_news_ai_daily*", recursive=True) + glob.glob("/opt/gaemigtp-news/backups/**/*us_news_ai*", recursive=True))[-5:]:
    print("  OTHER_BACKUP", b)
