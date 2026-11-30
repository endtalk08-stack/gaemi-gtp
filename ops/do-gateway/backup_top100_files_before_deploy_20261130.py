"""Back up and verify current TOP100 source files before server deployment."""
import hashlib, json, os
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
BACKUP = Path("/var/lib/gaemigtp-news/.top100-predeploy-20261130")
EXPECTED = {
    "backend/providers/kiwoom_us_rankings.py": "2691327c7b8412cc963a5707b7025e4f12c294c0",
    "backend/kiwoom_us_value_collector.py": "e347df173ae3bc0edd2303b4b03e012caf0ac8f2",
}

def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + bytes([0]) + data).hexdigest()

if not APP.is_dir() or APP.is_symlink():
    raise RuntimeError("application_directory_unavailable")
if BACKUP.is_symlink():
    raise RuntimeError("unsafe_backup_directory")
BACKUP.mkdir(mode=0o700, parents=False, exist_ok=True)
os.chmod(BACKUP, 0o700)
results = []
for rel, expected in EXPECTED.items():
    source = APP / rel
    if source.is_symlink() or not source.is_file():
        raise RuntimeError("server_source_missing_or_unsafe:" + rel)
    data = source.read_bytes()
    digest = blob_sha(data)
    dest = BACKUP / rel
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if dest.exists():
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != data:
            raise RuntimeError("existing_backup_mismatch:" + rel)
    else:
        fd = os.open(str(dest), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    if dest.read_bytes() != data:
        raise RuntimeError("backup_verification_failed:" + rel)
    results.append({
        "path": rel, "bytes": len(data), "server_git_blob_sha": digest,
        "matches_main_before_deploy": digest == expected,
        "backup_path": str(dest),
    })
print("TOP100_PREDEPLOY_BACKUP=" + json.dumps({
    "backup_root": str(BACKUP), "files": results,
}, ensure_ascii=True), flush=True)
print("BACKUP_VERIFIED", flush=True)
