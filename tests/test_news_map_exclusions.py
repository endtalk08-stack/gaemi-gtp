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
