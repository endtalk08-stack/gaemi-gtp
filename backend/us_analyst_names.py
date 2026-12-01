"""Korean company names used only by the analyst-news formatter.

Keep this dictionary separate from the shared earnings/company-name list so analyst
headline display can be improved without changing other widgets.
"""
KO = {
    "EGP": "이스트그룹 프로퍼티스",
    "DYN": "다인 테라퓨틱스",
    "USAR": "USA 레어어스",
    "COMP": "컴패스",
    "DG": "달러 제너럴",
    "IREN": "아이렌",
    "HMR": "하이드마 마리타임",
    "GRRR": "고릴라 테크놀로지",
    "ZION": "자이언스 뱅코프",
}


def name_for(ticker, original):
    """Prefer analyst-only Korean names, then preserve existing shared names."""
    if ticker in KO:
        return KO[ticker]
    from backend.us_earnings_names import KO as EARNINGS_KO
    return EARNINGS_KO.get(ticker) or original
