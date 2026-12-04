"""Read-only: sha256 of every deployed .py/.json/.service file, to compare with main."""
import hashlib, os
root = "/opt/gaemigtp-news/app"
for d, _, fs in os.walk(root):
    if "/." in d or "__pycache__" in d or "/venv" in d:
        continue
    for f in fs:
        if f.endswith((".py", ".json")):
            p = os.path.join(d, f)
            print("H", hashlib.sha256(open(p, "rb").read()).hexdigest()[:12], os.path.relpath(p, root))
