"""Read-only: list the AI news timer with its next run."""
import subprocess
print(subprocess.run(["systemctl", "list-timers", "--all", "--no-pager"], capture_output=True, text=True).stdout)
