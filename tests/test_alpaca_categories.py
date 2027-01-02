"""민재 2026-12-19: Alpaca AI picks 경영 (not 움직임) for new articles; saved 움직임 articles still export."""
import backend.us_alpaca_private as private
import backend.us_alpaca_public_export as export


def test_new_articles_choose_management_not_movement():
    assert "경영" in private.CATEGORIES and "움직임" not in private.CATEGORIES
    assert "인수합병, 경영, 법률" in private.PROMPT
    assert "움직임" not in private.PROMPT.split("분류는 ",1)[1].split(" 중 선택한다",1)[0]
    assert "임원·CEO 인사, 경영진 계약, 이사회·지배구조, 기부는 경영이다." in private.PROMPT


def test_export_keeps_saved_movement_rows_and_accepts_management():
    assert {"경영", "움직임"} <= export.CATEGORIES
