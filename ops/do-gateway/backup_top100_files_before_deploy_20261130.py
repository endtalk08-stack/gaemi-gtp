"""Back up current server copies of the two TOP100 files before deployment.
Runs as the restricted deploy account; no privileged paths or service actions.
"""
import hashlib, json, os, stat
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
BACKUP = Path.home() / ".gaemi-gateway" / "backups" / "top100-predeploy-20261130"
EXPECTED = {
    "backend/providers/kiwoom_us_rankings.py": "2691327c7b8412cc963a5707b7025e4f12c294c0",
    "backend/kiwoom_us_value_collector.py": "e347df173ae3bc0edd2303b4b03e012caf0ac8f2",
}

def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\\0" + data).hexdigest()

if not APP.is_dir() or APP.is_symlink():
    raise RuntimeError("application_directory_unavailable")
BACKUP.mkdir(mode=0o700, parents=True, exist_ok=False)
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
        "backup_relative_path": str(dest.relative_to(Path.home())),
    })
print("TOP100_PREDEPLOY_BACKUP=" + json.dumps({
    "backup_root": str(BACKUP.relative_to(Path.home())),
    "files": results,
}, ensure_ascii=True), flush=True)
print("BACKUP_VERIFIED", flush=True)
