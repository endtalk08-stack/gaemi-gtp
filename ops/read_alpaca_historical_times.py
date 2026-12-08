import datetime as dt
import hashlib
import json
import os
import pwd
import sqlite3
import subprocess
import time

DB = "/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3"
UNIT = "gaemigtp-alpaca-private.service"

def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat() if ts else None

uid = os.getuid()
try:
    username = pwd.getpwuid(uid).pw_name
except KeyError:
    username = str(uid)
print("IDENTITY=" + json.dumps({"uid": uid, "user": username, "groups": os.getgroups()}))

cutoff = time.time() - 2 * 86400
usage_cutoff = time.time() - 7 * 86400
with sqlite3.connect("file:" + DB + "?mode=ro", uri=True) as db:
    cols = [x[1] for x in db.execute("PRAGMA table_info(news)")]
    rows = db.execute(
        "SELECT id,created,ticker,title,status,recorded,analyzed_at,result "
        "FROM news WHERE created>=? ORDER BY created ASC,rowid ASC",
        (cutoff,),
    ).fetchall()
    usage_rows = db.execute(
        "SELECT id,at,reserved,actual FROM usage WHERE at>=? ORDER BY at ASC",
        (usage_cutoff,),
    ).fetchall()
    usage_out = [{
        "id": row[0], "at_utc": iso(row[1]), "reserved": row[2], "actual": row[3]
    } for row in usage_rows]
    out = []
    for ident, created, ticker, title, status, recorded, analyzed_at, result in rows:
        try:
            category = (json.loads(result or "{}") or {}).get("category", "")
        except (ValueError, TypeError):
            category = ""
        out.append({
            "feed_id": hashlib.sha256(("alpaca:" + str(ident)).encode()).hexdigest()[:16],
            "ticker": ticker, "title": title, "status": status, "category": category,
            "article_created_utc": iso(created), "received_utc": iso(recorded),
            "analyzed_at_utc": iso(analyzed_at),
        })
print("DB_SUMMARY=" + json.dumps({
    "rows_48h": len(out),
    "private_ready": sum(x["status"] == "private_ready" for x in out),
    "private_ready_missing_analyzed_at": sum(x["status"] == "private_ready" and not x["analyzed_at_utc"] for x in out),
    "columns": cols,
}, ensure_ascii=False))
print("DB_ROWS=" + json.dumps(out, ensure_ascii=False))
print("USAGE_ROWS=" + json.dumps(usage_out, ensure_ascii=False))

cmd = ["journalctl", "--no-pager", "--utc", "--unit", UNIT,
       "--since", "2026-12-07 00:00:00 UTC", "--output=json"]
try:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        print("JOURNAL_ERROR=" + json.dumps({"returncode": p.returncode, "stderr": p.stderr[-1200:]}, ensure_ascii=False))
    else:
        events = []
        for line in p.stdout.splitlines():
            try:
                entry = json.loads(line)
                msg = entry.get("MESSAGE", "")
                marker = "PRIVATE_RESULT="
                if marker not in msg:
                    continue
                payload = json.loads(msg.split(marker, 1)[1])
                us = int(entry.get("__REALTIME_TIMESTAMP", "0"))
                events.append({
                    "at_utc": dt.datetime.fromtimestamp(us / 1_000_000, dt.timezone.utc).isoformat(),
                    "ticker": payload.get("ticker"),
                    "status": payload.get("status"),
                    "category": payload.get("category", ""),
                    "pid": entry.get("_PID"),
                })
            except (ValueError, TypeError, KeyError):
                continue
        print("JOURNAL_SUMMARY=" + json.dumps({
            "exit": p.returncode, "bytes": len(p.stdout), "result_events": len(events),
            "first": events[0]["at_utc"] if events else None,
            "last": events[-1]["at_utc"] if events else None,
        }))
        print("JOURNAL_RESULTS=" + json.dumps(events, ensure_ascii=False))
except Exception as exc:
    print("JOURNAL_EXCEPTION=" + type(exc).__name__ + ":" + str(exc)[:500])
