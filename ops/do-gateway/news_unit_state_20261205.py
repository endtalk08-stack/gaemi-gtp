"""Read-only: when the original news worker stopped and how it is configured."""
import subprocess
for u in ("gaemigtp-news.service", "gaemigtp-tradingview-news.service"):
    print(subprocess.run(["systemctl", "show", u, "-p", "ActiveState,UnitFileState,InactiveEnterTimestamp,ActiveEnterTimestamp,ExecStart,FragmentPath,DropInPaths"], capture_output=True, text=True).stdout)
    print(subprocess.run(["systemctl", "cat", u, "--no-pager"], capture_output=True, text=True).stdout[-2500:])
