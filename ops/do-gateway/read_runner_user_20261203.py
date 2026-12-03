"""Read-only: which user runs gateway jobs, and the AI run progress."""
import os, subprocess, getpass
print("USER", getpass.getuser(), os.geteuid())
r = subprocess.run(["systemctl", "stop", "--dry-run", "gaemigtp-us-news-ai.service"], capture_output=True, text=True)
print("STOP_ERR", r.returncode, r.stderr.strip()[:200])
print("SUDO", subprocess.run(["sudo", "-n", "true"], capture_output=True, text=True).returncode)
print(subprocess.run(["journalctl", "-u", "gaemigtp-us-news-ai.service", "--since", "-15min", "--no-pager"], capture_output=True, text=True).stdout[-1200:])
