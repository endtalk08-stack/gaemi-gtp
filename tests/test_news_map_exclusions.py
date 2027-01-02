from backend.providers.sector_map_registry import load_registry, us_roster, korean_selection


def test_news_map_exclusions_leave_classification_registry_intact():
    registry = load_registry()
    assert registry is not None
    original = {s["ticker"] for g in registry["groups"] for s in g["US"]}
    expected = {"RTX", "CAT", "LIN", "WELL", "NEE", "COP", "SCCO", "PLD", "NEM", "SO", "EQIX", "DUK"}
    roster = us_roster(registry)
    symbols = set().union(*(set(group) for group in roster.values()))
    assert len(original) == 33 and len(roster) == 11 and len(symbols) == 21
    assert original - symbols == expected
    assert {"HD", "GE", "XOM", "CVX"} <= symbols
    assert all(not roster[k] for k in ("utilities", "materials", "real_estate"))
    assert sum(len(g["stocks"]) for g in korean_selection(registry)["groups"]) == 30

def test_hts_presentation_is_separate_from_the_eleven_sector_registry():
    from backend.providers.sector_map_registry import korean_hts_presentation, us_legacy_cap_reference
    p = korean_hts_presentation()
    assert p["view"] == "hts-cap30-presentation"
    assert len(p["groups"]) == 10
    symbols = {s["ticker"] for g in p["groups"] for s in g["stocks"]}
    assert len(symbols) == 30
    assert {"005930", "000660", "316140", "298040", "055550"} <= symbols
    assert not {"395400", "012630"} & symbols
    assert len(korean_selection()["groups"]) == 11
    assert set(us_legacy_cap_reference()["caps"]) == {"KO", "LNG", "VRT"}
