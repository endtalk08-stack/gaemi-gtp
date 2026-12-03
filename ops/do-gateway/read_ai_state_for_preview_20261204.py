"""Read-only: print the US AI state file (no secrets inside) for a preview."""
from pathlib import Path
print("STATE " + Path("/var/lib/gaemigtp-news/us-news-ai-state.json").read_text(encoding="utf-8").replace("\n", " "))
