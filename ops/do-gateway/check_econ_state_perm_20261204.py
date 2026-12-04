import os, stat, pwd, subprocess
p = "/var/lib/gaemigtp-news/us-econ-calendar-state.json"
st = os.stat(p)
print("PERM", oct(stat.S_IMODE(st.st_mode)), pwd.getpwuid(st.st_uid).pw_name)
out = subprocess.run(["systemctl", "show", "-p", "User", "gaemigtp-us-macro-news.service", "gaemigtp-us-econ-calendar.service"], capture_output=True, text=True).stdout
print("USERS", out.replace("\n", " | "))
