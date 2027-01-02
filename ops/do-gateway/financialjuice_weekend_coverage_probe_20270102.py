"""Read-only source audit. One RSS request, no translation or writes."""
import sys,json,datetime as dt,xml.etree.ElementTree as ET,subprocess,re
from email.utils import parsedate_to_datetime
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_macro_news as m
now=dt.datetime.now(dt.timezone.utc);kst=dt.timezone(dt.timedelta(hours=9))
def stamp(item):
    try:return parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(dt.timezone.utc)
    except (TypeError,ValueError):return None
def out(label,val):print(label+"="+json.dumps(val,ensure_ascii=False),flush=True)
source,category,url,rule,summary=m.FEEDS[0]
try:
    raw=m.fetch(url);rows=[(stamp(x),m.clean(x.findtext("title"))) for x in ET.fromstring(raw).iter("item")]
    rows=sorted([(a,b) for a,b in rows if a and b],reverse=True)
    eligible=m.parse_feed(raw,source,category,rule,now,summary)
    out("FJ_SOURCE",{"count":len(rows),"new15m":sum(a>=now-dt.timedelta(minutes=15) for a,b in rows),"new6h":sum(a>=now-dt.timedelta(hours=6) for a,b in rows),"recent":[{"at":a.astimezone(kst).isoformat(),"title":b[:180]} for a,b in rows[:6]],"parse_eligible":len(eligible),"fresh_eligible":sum(m.wire_translation_allowed(x,now) for x in eligible)})
except Exception as e:out("FJ_ERROR",type(e).__name__)
try:
    r=subprocess.run(["journalctl","-u","gaemigtp-us-macro-news.service","--since","12 hours ago","--no-pager","-o","cat"],capture_output=True,text=True,timeout=15)
    lines=[x for x in r.stdout.splitlines() if re.search(r"feed_error|translate_partial_error|wire_title_ending_filter|translate_failed|no_new|new[=:]|published|error",x,re.I)]
    # Print only fixed status/error type and counts; avoid headlines or configuration.
    out("FJ_LOGS",{"return":r.returncode,"lines":len(r.stdout.splitlines()),"filtered_errors":sum(bool(re.search(r"error|failed",x,re.I)) for x in lines),"last_safe":[x[:200] for x in lines[-8:] if '[us-macro-news]' in x and not re.search(r"key=|Bearer|token=",x,re.I)]})
except Exception as e:out("FJ_LOG_ERROR",type(e).__name__)
