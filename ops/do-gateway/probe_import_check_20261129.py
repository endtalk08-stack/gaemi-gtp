"""Read-only: the deployed news modules import cleanly, and the last runs of both collectors."""
import subprocess, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
import backend.news_rules, backend.us_macro_news, backend.us_econ_calendar, backend.us_analyst_news
print("IMPORT_OK keyword_test=%r" % backend.news_rules.keyword_for("OpenAI countersues Apple $AAPL", "법률"), flush=True)
for u in ("gaemigtp-us-macro-news.service", "gaemigtp-us-econ-calendar.service"):
    out = subprocess.run("systemctl show %s -p Result -p ExecMainExitTimestamp -p ExecMainStatus" % u, shell=True, capture_output=True, text=True).stdout
    print("SVC %s %s" % (u, out.replace("\n", " | ")), flush=True)
# after earnings news deploy
# after analyst news deploy
