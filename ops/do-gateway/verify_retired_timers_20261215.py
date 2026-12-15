#!/usr/bin/env python3
"""Read-only: confirm the retired 120b timers have no next run; market AI timers unchanged."""
import subprocess
def sh(c):
    r=subprocess.run(["bash","-c",c],capture_output=True,text=True); return (r.stdout+r.stderr).strip()
for u in ["gaemigtp-us-news-ai.timer","gaemigtp-us-stock-analysis.timer","gaemigtp-us-market-news.timer","gaemigtp-us-market-ai.timer"]:
    print("S| %s enabled=%s active=%s next=%s calendar=%s" % (u, sh(f"systemctl is-enabled {u}"), sh(f"systemctl is-active {u}"),
        sh(f"systemctl show {u} -p NextElapseUSecRealtime --value"), sh(f"grep -h OnCalendar /etc/systemd/system/{u}")))
print("S| LIST="+sh("systemctl list-timers --all --no-pager | grep -E 'news-ai|stock-analysis|market-ai|market-news'").replace("\n"," || "))
