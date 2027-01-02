"""One-time deterministic registration and readback, preserving the former profile object."""
import json,sys
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.kr_popular_full10_test import storage_environment
from backend import kr_company_registry as job
from backend.us_news_shared import read_r2_json
storage_environment()
legacy=read_r2_json(job.LEGACY_REGISTRY_KEY)
job.main(migrate=True)
result=read_r2_json(job.REGISTRY_KEY)
master=job.master_index(read_r2_json(job.MASTER_KEY),job.taxonomy())
assert result["schema_version"]==2 and result["ok"] and isinstance(result["items"],dict)
assert len(result["items"])>=1500 and all(
    code in master and all(row.get(k)==value for k,value in master[code].items())
    for code,row in result["items"].items())
same=sum(1 for code,r in legacy.get("items",{}).items() if code in result["items"] and result["items"][code].get("intro")==r.get("intro") and result["items"][code].get("name")==r.get("name"))
assert read_r2_json(job.LEGACY_REGISTRY_KEY)==legacy
print("KR_REGISTRY_MIGRATION="+json.dumps({"master_codes":len(master),"registered_names":len(result["items"]),"legacy_profiles":len(legacy.get("items",{})),"unchanged_intros":same,"legacy_unchanged":True,"model_calls":0}),flush=True)
