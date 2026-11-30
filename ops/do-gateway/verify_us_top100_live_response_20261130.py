"""Read-only Kiwoom rank response check. No writes, subscriptions, or chart requests."""
import ast
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys

APP = Path("/opt/gaemigtp-news/app")
RANKING = APP / "backend/providers/kiwoom_us_rankings.py"
raw = RANKING.read_bytes()
blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
if blob != "a0aba47de5940d86153d80e7c0abeb174cff6793":
    raise RuntimeError("unexpected_server_ranking_version")
sys.path.insert(0, str(APP))
# Reuse the same configured credentials as the existing ranking service.
# Do not print, export, or persist credential values or tokens.
keys = {"GAEMI_KIWOOM_APP_KEY", "GAEMI_KIWOOM_APP_SECRET"}
for line in Path("/etc/gaemigtp/kiwoom.env").read_text().splitlines():
    name, sep, value = line.partition("=")
    if sep and name.strip() in keys and name.strip() not in os.environ:
        parts = shlex.split(value, comments=True)
        if len(parts) == 1:
            os.environ[name.strip()] = parts[0]
if not all(os.environ.get(k) for k in keys):
    raise RuntimeError("configured_kiwoom_credentials_unavailable")
from backend.providers import kiwoom_us_rankings as rankings
import requests
import time

def main():
    token = rankings.issue_access_token()
    records = []
    used = set()
    key = None
    for page_number in range(1, 4):
        headers = {"Content-Type": "application/json;charset=UTF-8",
                   "authorization": "Bearer " + token, "api-id": rankings.RANKING_ID}
        if key is not None:
            headers.update({"cont-yn": "Y", "next-key": key})
            time.sleep(0.4)
        response = requests.post(rankings.US_RANKING_PATH, json=rankings.RANKING_REQUEST,
                                 headers=headers, timeout=10, allow_redirects=False)
        if response.status_code != 200:
            print("RANK_HTTP_STATUS=" + str(response.status_code), flush=True)
            break
        data = response.json()
        if str(data.get("return_code", 0)) not in ("0", "0000"):
            print("RANK_API_REJECTED", flush=True)
            break
        rows = data.get("result_list")
        if not isinstance(rows, list):
            raise RuntimeError("invalid_rank_response")
        records.extend(rows)
        cont = response.headers.get("cont-yn", "").upper() == "Y"
        print("PAGE=" + json.dumps({"number": page_number, "rows": len(rows),
                                     "continuation": cont}), flush=True)
        if len(records) >= 100 or not cont:
            break
        key = response.headers.get("next-key", "")
        if not key or len(key) > 50 or key in used:
            break
        used.add(key)
    ranks, symbols = [], []
    for record in records[:100]:
        if isinstance(record, (list, tuple)):
            record = dict(zip(rankings.FIELDS, record))
        if not isinstance(record, dict):
            break
        try:
            rank = int(str(record.get("rank")).strip())
        except (ValueError, TypeError):
            break
        row = rankings._normalize_row(record, len(ranks)+1)
        if row is None:
            break
        ranks.append(rank)
        symbols.append(row["symbol"])
    complete = ranks == list(range(1,101)) and len(set(symbols)) == 100
    print("RANK_CHECK=" + json.dumps({"received_rows": len(records),
        "valid_unique_symbols": len(set(symbols)), "complete_top100": complete,
        "first_rank": ranks[0] if ranks else None, "last_rank": ranks[-1] if ranks else None,
        "new_subscriptions": 0, "chart_requests": 0, "saved_files": 0}), flush=True)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("RANK_CHECK_ERROR=" + type(exc).__name__, flush=True)
        raise SystemExit(1)
