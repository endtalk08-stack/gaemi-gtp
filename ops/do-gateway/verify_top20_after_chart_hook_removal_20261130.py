"""Read-only wait for one TOP20 timer cycle and ensure chart bootstrap is not triggered."""
import json, subprocess, time
from datetime import datetime, timezone

start=datetime.now(timezone.utc)
deadline=time.monotonic()+360
def run(args):
    p=subprocess.run(args,capture_output=True,text=True,timeout=15,check=False)
    return p.returncode,p.stdout.strip()
seen=False
while time.monotonic()<deadline:
    rc,props=run(["systemctl","show","gaemigtp-kiwoom-us-value.timer",
        "--property=ActiveState,SubState,UnitFileState"])
    rc2,hook=run(["systemctl","show","gaemigtp-kiwoom-us-value.service","--property=OnSuccess"])
    rc3,logs=run(["journalctl","-u","gaemigtp-kiwoom-us-value.service",
        "-u","gaemigtp-kiwoom-us-chart-bootstrap.service",
        "--since",start.isoformat(),"--no-pager","-o","short-iso"])
    if rc3 != 0:
        print("JOURNAL_ACCESS=unavailable",flush=True)
        raise SystemExit("journal_read_unavailable")
    lines=logs.splitlines()
    top20=[x for x in lines if "gaemigtp-kiwoom-us-value.service" in x]
    chart=[x for x in lines if "gaemigtp-kiwoom-us-chart-bootstrap.service" in x
           and ("Starting " in x or "Started " in x or "Main process" in x)]
    finished=any(("Succeeded." in x or "Finished " in x) and
                 "gaemigtp-kiwoom-us-value.service" in x for x in top20)
    if finished:
        seen=True
        break
    time.sleep(10)
print("POST_CHANGE_CHECK="+json.dumps({
    "since_utc":start.isoformat(),"top20_timer":props.splitlines(),
    "top20_service_hook":hook.splitlines(),"top20_cycle_completed":seen,
    "top20_recent_log_lines":top20[-12:],"chart_bootstrap_start_or_process_lines":chart[-12:],
    "chart_bootstrap_retriggered":bool(chart)},ensure_ascii=False),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
if not seen:
    raise SystemExit("top20_cycle_not_observed_within_window")
if chart:
    raise SystemExit("chart_bootstrap_still_triggered")
