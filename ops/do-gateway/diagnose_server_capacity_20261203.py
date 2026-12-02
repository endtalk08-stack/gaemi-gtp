"""Read-only 30-day capacity and workload audit for gaemiGTP DigitalOcean host."""
import collections
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

def emit(name, data):
    print(name + "=" + json.dumps(data, ensure_ascii=False, default=str), flush=True)

def command(args, timeout=20):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
        return p.returncode, p.stdout, p.stderr
    except Exception as exc:
        return 998, "", type(exc).__name__ + ": " + str(exc)

def read_mem():
    out = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, val = line.split(":", 1)
        if key in {"MemTotal", "MemAvailable", "MemFree", "Buffers", "Cached",
                   "SwapTotal", "SwapFree", "SReclaimable", "Shmem"}:
            out[key + "_kib"] = int(val.strip().split()[0])
    total = out.get("MemTotal_kib", 0)
    avail = out.get("MemAvailable_kib", 0)
    out["used_pct_estimate"] = round((total - avail) * 100 / total, 1) if total else None
    swap_total = out.get("SwapTotal_kib", 0)
    out["swap_used_pct"] = round((swap_total - out.get("SwapFree_kib", 0)) * 100 / swap_total, 1) if swap_total else 0
    return out

def cpu_ticks():
    fields = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
    nums = [int(x) for x in fields]
    return sum(nums), nums[3] + (nums[4] if len(nums) > 4 else 0)

def read_pressure():
    out = {}
    for name in ("cpu", "memory", "io"):
        p = Path("/proc/pressure") / name
        if p.is_file():
            out[name] = p.read_text().strip().splitlines()
    return out

def disk_info(path):
    p = Path(path)
    if not p.exists():
        return {"path": path, "exists": False}
    try:
        u = shutil.disk_usage(path)
        st = os.statvfs(path)
        total_i = st.f_files
        free_i = st.f_favail
        return {"path": path, "total_gib": round(u.total / 2**30, 2),
                "used_gib": round(u.used / 2**30, 2),
                "free_gib": round(u.free / 2**30, 2),
                "used_pct": round(u.used * 100 / u.total, 1) if u.total else None,
                "inode_used_pct": round((total_i - free_i) * 100 / total_i, 1) if total_i else None}
    except Exception as exc:
        return {"path": path, "error": type(exc).__name__}

def proc_top(sort_key, n=8):
    rc, out, err = command(["ps", "-eo", "pid,ppid,user,comm,pcpu,pmem,rss,etimes",
                            "--sort=" + sort_key], timeout=10)
    rows = out.splitlines()
    return rows[:n + 1] if rc == 0 else {"error": err[:200]}

def journal_json(args, timeout=45):
    rc, out, err = command(["journalctl", "--since", "30 days ago", "--no-pager", "-o", "json"] + args, timeout)
    rows = []
    if rc == 0:
        for line in out.splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rc, rows, err

def main():
    now = dt.datetime.now(dt.timezone.utc)
    emit("IDENTITY", {"host": os.uname().nodename, "checked_at_utc": now.isoformat(),
                      "window_start_utc": (now - dt.timedelta(days=30)).isoformat(),
                      "uptime_seconds": int(float(Path("/proc/uptime").read_text().split()[0])),
                      "cpu_count": os.cpu_count(), "load_1_5_15": os.getloadavg()})
    first = cpu_ticks()
    time.sleep(10)
    second = cpu_ticks()
    total_delta = second[0] - first[0]
    idle_delta = second[1] - first[1]
    emit("CPU", {"sample_seconds": 10,
                 "busy_pct": round((total_delta - idle_delta) * 100 / total_delta, 1) if total_delta else None,
                 "load_1_5_15": os.getloadavg(), "cpu_count": os.cpu_count()})
    mem = read_mem()
    emit("MEMORY", mem)
    emit("DISKS", [disk_info(p) for p in ("/", "/opt", "/opt/gaemigtp-news/app",
                                           "/var", "/var/lib/gaemigtp-news", "/var/log", "/tmp")])
    emit("TOP_CPU_PROCESSES", proc_top("-pcpu"))
    emit("TOP_MEMORY_PROCESSES", proc_top("-rss"))
    net = {}
    try:
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
            iface, values = line.split(":", 1)
            vals = [int(x) for x in values.split()]
            if iface.strip() != "lo":
                net[iface.strip()] = {"rx_bytes_since_boot": vals[0], "tx_bytes_since_boot": vals[8]}
    except Exception:
        net = {"error": "unavailable"}
    emit("NETWORK_COUNTERS_SINCE_BOOT", net)

    rc, units, err = command(["systemctl", "list-units", "--all", "--no-legend", "--no-pager",
                              "gaemigtp-*.service", "gaemigtp-*.timer"], timeout=15)
    unit_names = sorted({line.split()[0] for line in units.splitlines() if line.split()})
    properties = []
    props = "ActiveState,SubState,Result,NRestarts,MainPID,MemoryCurrent,MemoryPeak,CPUUsageNSec,TasksCurrent,ExecMainStartTimestamp,ExecMainExitTimestamp"
    for unit in unit_names:
        r, out, e = command(["systemctl", "show", unit, "--property=" + props, "--no-pager"], timeout=8)
        properties.append({"unit": unit, "properties": out.strip().splitlines() if r == 0 else ["unavailable"]})
    emit("GAEMI_SYSTEMD_UNITS", properties)
    rc, timers, err = command(["systemctl", "list-timers", "--all", "--no-legend", "--no-pager"], timeout=15)
    emit("GAEMI_TIMERS", [line.strip() for line in timers.splitlines() if "gaemigtp-" in line])
    rc, failed, err = command(["systemctl", "--failed", "--no-legend", "--no-pager"], timeout=15)
    emit("FAILED_UNITS", [line.strip() for line in failed.splitlines() if "gaemigtp-" in line] if rc == 0 else {"error": err[:300]})

    rc, warning_rows, err = journal_json(["-p", "warning"], timeout=60)
    if rc == 0:
        by_unit = collections.Counter((x.get("_SYSTEMD_UNIT") or x.get("_COMM") or "system") for x in warning_rows)
        gaemi_rows = [x for x in warning_rows if str(x.get("_SYSTEMD_UNIT", "")).startswith("gaemigtp-")]
        emit("JOURNAL_30D_WARNINGS", {"total_warning_or_worse": len(warning_rows),
             "by_unit_top": by_unit.most_common(20), "gaemigtp_warning_count": len(gaemi_rows)})
    else:
        emit("JOURNAL_30D_WARNINGS", {"available": False, "error": err[:300]})

    rc, error_rows, err = journal_json(["-p", "err"], timeout=60)
    if rc == 0:
        by_unit = collections.Counter((x.get("_SYSTEMD_UNIT") or x.get("_COMM") or "system") for x in error_rows)
        emit("JOURNAL_30D_ERRORS", {"total_errors": len(error_rows), "by_unit_top": by_unit.most_common(20)})
    else:
        emit("JOURNAL_30D_ERRORS", {"available": False, "error": err[:300]})

    rc, kernel_rows, err = journal_json(["-k"], timeout=60)
    if rc == 0:
        patterns = {"oom": re.compile(r"out of memory|oom-kill|oom killer|killed process", re.I),
                    "disk_io": re.compile(r"I/O error|blk_update_request|buffer I/O", re.I),
                    "disk_full": re.compile(r"no space left|filesystem.*full", re.I)}
        counts = {k: sum(1 for x in kernel_rows if pat.search(str(x.get("MESSAGE", ""))))
                  for k, pat in patterns.items()}
        emit("KERNEL_30D_RISK_EVENTS", counts)
    else:
        emit("KERNEL_30D_RISK_EVENTS", {"available": False, "error": err[:300]})

    rc, journal_disk, err = command(["journalctl", "--disk-usage", "--no-pager"], timeout=10)
    emit("JOURNAL_DISK_USAGE", journal_disk.strip() if rc == 0 else err[:300])

    sar = shutil.which("sar")
    candidates = []
    for root in (Path("/var/log/sysstat"), Path("/var/log/sa")):
        if root.is_dir():
            candidates.extend(p for p in root.glob("sa[0-9][0-9]") if p.is_file() and not p.is_symlink()
                              and p.stat().st_mtime >= time.time() - 30 * 86400)
    history = []
    if sar:
        for p in sorted(set(candidates)):
            entry = {"file": p.name}
            for opt in ("-u", "-r", "-d", "-n DEV"):
                r, out, e = command([sar, opt, "-f", str(p)], timeout=15)
                averages = [line.strip() for line in out.splitlines() if line.strip().startswith("Average:")]
                entry[opt] = averages[-3:] if r == 0 and averages else ("no_average" if r == 0 else "unavailable")
            history.append(entry)
    emit("SYSSTAT_30D_HISTORY", {"sar_installed": bool(sar), "files_found": len(candidates),
                                  "daily_averages": history[:35]})
    rc, sysstat, err = command(["systemctl", "show", "sysstat-collect.timer",
                                "--property=ActiveState,SubState"], timeout=8)
    emit("SYSSTAT_TIMER", sysstat.strip().splitlines() if rc == 0 else ["unavailable"])

    print("READ_ONLY_CAPACITY_AUDIT_COMPLETE", flush=True)

if __name__ == "__main__":
    main()
