"""Read-only readiness check for the independent broadcast quote test.

This public workflow logs only READY/NOT_READY, never quotes, credentials,
credential names, account details, or file contents.
"""
import stat
from pathlib import Path


def safe_config_present():
    try:
        info = Path("/etc/gaemigtp/broadcast-popular.env").lstat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077


if __name__ == "__main__":
    print("BROADCAST_TEST_INPUTS=" + ("READY" if safe_config_present() else "NOT_READY"), flush=True)
