"""Read-only: the installed AI news timer definition and drop-ins."""
import subprocess
print(subprocess.run(["systemctl", "cat", "gaemigtp-us-news-ai.timer"], capture_output=True, text=True).stdout)
print(subprocess.run(["systemctl", "show", "gaemigtp-us-news-ai.timer", "-p", "TimersCalendar", "-p", "FragmentPath", "-p", "DropInPaths"], capture_output=True, text=True).stdout)
