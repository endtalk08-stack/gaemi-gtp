import json
import pytest
from backend.us_top100_publish import build_payload, publish_top100

def src(n=100, at="2026-12-03T23:10:01+00:00"):
    return {"captured_at": at, "items": [{"rank": i, "symbol": "S%d" % i, "name": "n%d" % i,
            "exchange": "ND", "price": 1.0} for i in range(1, n + 1)]}

def test_payload_has_no_price_and_100_rows():
    p = build_payload(src(120))
    assert p["count"] == 100 and "price" not in p["items"][0]
    assert p["items"][0] == {"rank": 1, "symbol": "S1", "name": "n1", "exchange": "ND"}

def test_rejects_short_source():
    with pytest.raises(ValueError):
        build_payload(src(3))

def test_uploads_once_per_capture(tmp_path):
    s = tmp_path / "top.json"; st = tmp_path / "state.json"
    s.write_text(json.dumps(src()), encoding="utf-8")
    calls = []
    up = lambda payload, key: calls.append(key)
    assert publish_top100(source_path=s, state_path=st, upload=up) == "uploaded"
    assert publish_top100(source_path=s, state_path=st, upload=up) == "unchanged"
    assert calls == ["news/stocks/us/TOP100.json"]

def test_failed_upload_keeps_state(tmp_path):
    s = tmp_path / "top.json"; st = tmp_path / "state.json"
    s.write_text(json.dumps(src()), encoding="utf-8")
    def bad(payload, key): raise RuntimeError("r2_upload_failed")
    with pytest.raises(RuntimeError):
        publish_top100(source_path=s, state_path=st, upload=bad)
    assert not st.exists()
