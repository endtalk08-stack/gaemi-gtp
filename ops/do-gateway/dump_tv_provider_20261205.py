"""Read-only: print the deployed TradingView news provider used by fetch_stock_news."""
print(open("/opt/gaemigtp-news/app/backend/providers/tradingview_news.py", encoding="utf-8").read())
