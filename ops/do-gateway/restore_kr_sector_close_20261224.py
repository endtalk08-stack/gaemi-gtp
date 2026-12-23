"""Recover the verified 2026-12-23 regular close from the actual 04:48 route.
One-time restoration only. Source: gateway verification run 51423124203.
Never overwrite a newer valid snapshot.
"""
import datetime as dt
import json
import sys
sys.path.insert(0, '/opt/gaemigtp-news/app')
from backend.providers import kiwoom_kr_sectors as sector

SEED=json.loads("{\"ok\":true,\"market\":\"kr\",\"source\":\"kiwoom:ka20003+ka20002\",\"as_of\":\"2026-12-24T04:48:46+09:00\",\"mode\":\"closed\",\"stale\":false,\"layout_version\":2,\"sector_count\":44,\"benchmarks\":[{\"id\":\"kospi\",\"change_pct\":0.97},{\"id\":\"kosdaq\",\"change_pct\":-0.5},{\"id\":\"krx300\",\"change_pct\":0.75}],\"items\":[{\"code\":\"018\",\"name\":\"건설\",\"market_name\":\"코스피\",\"change_pct\":4.87,\"stocks\":[{\"symbol\":\"005960\",\"name\":\"동부건설\",\"change_pct\":13.08},{\"symbol\":\"002780\",\"name\":\"진흥기업\",\"change_pct\":11.33},{\"symbol\":\"000720\",\"name\":\"현대건설\",\"change_pct\":9.26}],\"rank\":1},{\"code\":\"012\",\"name\":\"기계·장비\",\"market_name\":\"코스피\",\"change_pct\":4.06,\"stocks\":[{\"symbol\":\"034020\",\"name\":\"두산에너빌리티\",\"change_pct\":10.21},{\"symbol\":\"100840\",\"name\":\"SNT에너지\",\"change_pct\":6.64},{\"symbol\":\"018880\",\"name\":\"한온시스템\",\"change_pct\":5.93}],\"rank\":2},{\"code\":\"011\",\"name\":\"금속\",\"market_name\":\"코스피\",\"change_pct\":4.03,\"stocks\":[{\"symbol\":\"004560\",\"name\":\"현대비앤지스틸\",\"change_pct\":18.94},{\"symbol\":\"010130\",\"name\":\"고려아연\",\"change_pct\":11.02},{\"symbol\":\"001080\",\"name\":\"MH머트리얼즈\",\"change_pct\":9.06}],\"rank\":3},{\"code\":\"125\",\"name\":\"의료·정밀기기\",\"market_name\":\"코스닥\",\"change_pct\":-2.09,\"stocks\":[{\"symbol\":\"491000\",\"name\":\"리브스메드\",\"change_pct\":-25.52},{\"symbol\":\"0013Y0\",\"name\":\"엠에스바이오\",\"change_pct\":-7.36},{\"symbol\":\"131290\",\"name\":\"티에스이\",\"change_pct\":-5.39}],\"rank\":44}]}")
now=dt.datetime.now(sector.KST)
assert sector.verified_snapshot(SEED,now), "verified seed outside recovery window"
old=sector.load_last_good(now)
if old is None or dt.datetime.fromisoformat(old["as_of"]) < dt.datetime.fromisoformat(SEED["as_of"]):
    sector.save_last_good(SEED)
saved=sector.load_last_good(now)
assert saved is not None and dt.datetime.fromisoformat(saved["as_of"]) >= dt.datetime.fromisoformat(SEED["as_of"])
print("KR_CLOSE_RECOVERY="+json.dumps({"as_of":saved["as_of"],"items":[[x["rank"],x["name"],x["change_pct"]] for x in saved["items"]],"benchmarks":saved["benchmarks"]},ensure_ascii=False),flush=True)
