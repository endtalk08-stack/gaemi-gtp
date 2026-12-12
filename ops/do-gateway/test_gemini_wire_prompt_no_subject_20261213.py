"""One-off Gemini translation of the six approved missing wire articles, using the deployed prompt."""
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend import us_macro_news as job
ROWS = [
  {
    "id": "028573f08040f19a",
    "title_en": "Yemen's Houthis: pumping station targeted on Saudi Arabia's east-west pipeline"
  },
  {
    "id": "2d112bf717445779",
    "title_en": "Yemen's Houthis: attack on Saudi Arabia's Jeddah port"
  },
  {
    "id": "16ae3a363fa7486f",
    "title_en": "Canada's PM Carney: Canada and India conclude talks on broad free trade deal"
  },
  {
    "id": "f4ab298e97269f54",
    "title_en": "Israel's PM Eisenkot has appointed Ron Prosor as Israel's next ambassador to US - Israel's Channel 14 News"
  },
  {
    "id": "f2e1287e670edcc0",
    "title_en": "India govt: Canada and India finalize talks on comprehensive economic partnership agreement"
  },
  {
    "id": "4e460b910ef9b508",
    "title_en": "India govt: Canada-India trade pact targets bilateral commerce of CAD 70 billion by 2030"
  }
]
now=dt.datetime.now(dt.timezone.utc)
state={}
with tempfile.TemporaryDirectory() as tmp:
    results, provider=job.generate_gemini_wire_keywords(ROWS,state=state,now=now,state_path=Path(tmp)/"state.json",translate_titles=True)
    valid={k:v for k,v in results.items() if job.wire_title_ends_with_da(v.get("title")) and v.get("headline_keyword")}
    q=state.get("gemini_quota",{})
    print("WIRE_SIX_GENERATED="+json.dumps({"results":valid,"missing":[r["id"] for r in ROWS if r["id"] not in valid],"provider":provider,"quota":q},ensure_ascii=False),flush=True)
