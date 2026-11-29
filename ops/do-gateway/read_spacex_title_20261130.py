"""Read-only: print the stored Korean title for the SpaceX/Starlink wire headline."""
import json
state = json.load(open("/var/lib/gaemigtp-news/us-macro-news-state.json"))
for row in state.get("items", []):
    en = row.get("title_en") or ""
    if "SpaceX" in en or "Starlink" in en or "patently false" in en:
        print("EN:", en)
        print("KO:", row.get("title"))
        print("AT:", row.get("published_at"), "haeyo:", row.get("haeyo"))
print("done")
