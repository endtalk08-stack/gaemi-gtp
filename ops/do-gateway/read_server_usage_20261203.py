"""Read-only: server resource usage (CPU, memory, disk, network since boot) and today's API call counts."""
import json, os, subprocess, time, datetime as dt
run = lambda *a: subprocess.run(list(a), capture_output=True, text=True).stdout
up = float(open("/proc/uptime").read().split()[0]); days = up / 86400
print("UPTIME_DAYS %.2f" % days, "LOAD", open("/proc/loadavg").read().split()[:3], "CPUS", os.cpu_count())
mem = dict((l.split(":")[0], int(l.split()[1])) for l in open("/proc/meminfo"))
print("MEM_MB total=%d used=%d available=%d swap_used=%d" % (mem["MemTotal"]//1024, (mem["MemTotal"]-mem["MemAvailable"])//1024,
      mem["MemAvailable"]//1024, (mem["SwapTotal"]-mem["SwapFree"])//1024))
st = os.statvfs("/"); print("DISK_GB total=%.1f used=%.1f" % (st.f_blocks*st.f_frsize/1e9, (st.f_blocks-st.f_bfree)*st.f_frsize/1e9))
for line in open("/proc/net/dev").read().splitlines()[2:]:
    name, data = line.split(":"); f = data.split()
    if name.strip() in ("eth0", "ens3", "ens4", "enp1s0"):
        rx, tx = int(f[0]), int(f[8])
        print("NET %s since_boot rx=%.2fGB tx=%.2fGB per_day rx=%.2fGB tx=%.2fGB" % (name.strip(), rx/1e9, tx/1e9, rx/1e9/days, tx/1e9/days))
cpu = open("/proc/stat").readline().split()[1:]; cpu = list(map(int, cpu)); idle = cpu[3] + cpu[4]
print("CPU_BUSY_SINCE_BOOT %.1f%%" % (100 * (1 - idle / sum(cpu))))
print("TOP_PROCS"); print(run("ps", "-eo", "pcpu,pmem,rss,etime,comm,args", "--sort=-pcpu")[:1600])
for name, path, key in (("TV_COLLECT", "/var/lib/gaemigtp-news/tv-news-raw.json", "requests"),
                        ("ECON", "/var/lib/gaemigtp-news/us-econ-calendar-state.json", "requests")):
    try:
        s = json.load(open(path)); print(name, "day", s.get("requests_day") or s.get("day"), "requests", s.get(key))
    except Exception as exc:
        print(name, "ERR", type(exc).__name__)
