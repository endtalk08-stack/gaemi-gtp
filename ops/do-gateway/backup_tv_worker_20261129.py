"""Back up the old TradingView news worker source before it is replaced by a no-op (owner asked to stop it)."""
import pathlib, shutil
src = pathlib.Path("/opt/gaemigtp-news/app/backend/tradingview_news_worker.py")
dst = pathlib.Path("/var/lib/gaemigtp-news/tradingview_news_worker.py.bak-20261129")
shutil.copyfile(src, dst)
print("BACKUP_OK %s %d bytes" % (dst, dst.stat().st_size), flush=True)
