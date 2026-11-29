"""Stopped at the owner's request (2026-11-29): the old TradingView news collector made API requests
every minute. This file intentionally does nothing and exits successfully, so systemd
(Restart=on-failure) does not start it again. The previous source is backed up on the server at
/var/lib/gaemigtp-news/tradingview_news_worker.py.bak-20261129.
"""


def main():
    print("[tradingview-news] stopped by owner request; no requests are made", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
