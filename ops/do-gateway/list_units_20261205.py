"""Read-only: state of every gaemigtp unit and timer."""
import subprocess
for args in (["systemctl", "list-units", "--all", "--no-pager", "--plain", "gaemigtp*"],
             ["systemctl", "list-timers", "--all", "--no-pager", "gaemigtp*"],
             ["systemctl", "list-unit-files", "--no-pager", "gaemigtp*"]):
    print(subprocess.run(args, capture_output=True, text=True).stdout[-5000:])
