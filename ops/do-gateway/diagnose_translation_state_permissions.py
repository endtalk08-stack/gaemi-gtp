import os, stat, tempfile
from pathlib import Path

paths = [
    Path("/var/lib/gaemigtp-news"),
    Path("/var/lib/gaemigtp-news/us-macro-news-state.json"),
    Path("/var/lib/gaemigtp-news/translate.env"),
    Path("/var/lib/gaemigtp-news/r2.env"),
]
print("RUN_UID=%d RUN_GID=%d" % (os.getuid(), os.getgid()))
for path in paths:
    try:
        st = path.stat()
        print("PATH=%s MODE=%04o UID=%d GID=%d READ=%s WRITE=%s" %
              (path, stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid,
               os.access(path, os.R_OK), os.access(path, os.W_OK)))
    except Exception as exc:
        print("PATH=%s ERROR=%s" % (path, type(exc).__name__))
try:
    fd, name = tempfile.mkstemp(prefix=".gaemi-permission-check-", dir=str(paths[0]))
    os.close(fd)
    os.unlink(name)
    print("STATE_DIRECTORY_TEMP_WRITE=success")
except Exception as exc:
    print("STATE_DIRECTORY_TEMP_WRITE=%s" % type(exc).__name__)
