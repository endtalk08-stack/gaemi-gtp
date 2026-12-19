"""Read-only: sample sentences for the hourly option news, from Friday 2026-12-18 data (Alpaca,
GET only). Compares the whole day with the day up to 15:00 New York. No state writes, no publish.
Key values are never printed."""
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in Path("/etc/gaemigtp/news-worker.env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))
from backend.us_option_flow_news import Alpaca, parse_contract, DATA
from backend.us_analyst_names import name_for

DAY = "2026-12-18"
CUT = "2026-12-18T20:00:00Z"   # 15:00 New York
SYMBOLS = ["NVDA", "TSLA", "AAPL", "MSFT"]
client = Alpaca()


def josa(word, a, b):
    ch = word[-1]
    return word + (a if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else b)


def strike(v):
    return ("%.3f" % v).rstrip("0").rstrip(".")


for sym in SYMBOLS:
    snaps = {}
    for page in client.pages(DATA + "/v1beta1/options/snapshots/" + sym,
                             {"feed": "indicative", "limit": 1000, "expiration_date_gte": DAY}, "snapshots"):
        snaps.update(page)
    vol = {}
    for o, s in snaps.items():
        bar = (s or {}).get("dailyBar") or {}
        if str(bar.get("t", "")).startswith(DAY) and int(bar.get("v") or 0) > 0:
            vol[o] = int(bar["v"])
    calls = sum(v for o, v in vol.items() if parse_contract(o)[2] == "C")
    puts = sum(v for o, v in vol.items() if parse_contract(o)[2] == "P")
    # volume up to 15:00 New York, from hourly bars of contracts with 50+ contracts today
    busy = [o for o, v in vol.items() if v >= 50]
    early = {"C": 0, "P": 0}
    covered = 0
    for i in range(0, len(busy), 100):
        chunk = busy[i:i + 100]
        for page in client.pages(DATA + "/v1beta1/options/bars", {
                "symbols": ",".join(chunk), "timeframe": "1Hour", "start": DAY + "T13:00:00Z",
                "end": DAY + "T22:00:00Z", "limit": 10000}, "bars"):
            for o, bars in page.items():
                for b in bars:
                    covered += int(b.get("v") or 0)
                    if b.get("t", "") < CUT:
                        early[parse_contract(o)[2]] += int(b.get("v") or 0)
    stock = client.get(DATA + "/v2/stocks/" + sym + "/snapshot?feed=iex")
    price = ((stock.get("dailyBar") or {}).get("c")) or ((stock.get("latestTrade") or {}).get("p"))
    top = max(vol, key=vol.get)
    _r, expiry, right, k = parse_contract(top)
    total = calls + puts
    c_now = round(calls * 100 / total)
    e_total = early["C"] + early["P"]
    c_prev = round(early["C"] * 100 / e_total) if e_total else None
    name = name_for(sym, sym)
    if c_prev is None:
        move = ""
    elif c_now - c_prev >= 2:
        move = " 한 시간 전보다 콜 쪽으로 %d%%포인트 옮겨갔습니다." % (c_now - c_prev)
    elif c_prev - c_now >= 2:
        move = " 한 시간 전보다 풋 쪽으로 %d%%포인트 옮겨갔습니다." % (c_prev - c_now)
    else:
        move = " 한 시간 전과 비슷합니다."
    gap = (k - price) / price * 100
    e = dt.date.fromisoformat(expiry)
    text = ("옵션 정보입니다. %s 현재 콜 %d%%, 풋 %d%%입니다.%s 가장 많이 거래된 옵션은 %d월 %d일 만기 행사가 %s달러 %s으로, "
            "지금 주가 %s달러보다 %.1f%% %s입니다." % (josa(name, "은", "는"), c_now, 100 - c_now, move, e.month, e.day,
                                                 strike(k), "콜" if right == "C" else "풋", strike(round(price, 2)),
                                                 abs(gap), "위" if gap >= 0 else "아래"))
    print("RAW", sym, json.dumps({"contracts": len(vol), "calls": calls, "puts": puts, "early": early,
                                  "bars_volume": covered, "top": top, "top_volume": vol[top], "price": price}))
    print("TEXT", text)
print("API_CALLS", client.calls)
