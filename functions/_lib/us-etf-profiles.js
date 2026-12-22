// Generated from backend/data/us/etf_profiles.json by scripts/build_us_etf_profiles_js.py.
export const US_ETF_REGISTRY = {
  "version": 1,
  "updated_at": "2026-12-23",
  "description": "ETF 소개와 주요 구성 종목. 기존 섹터·테마 등록표의 ETF에 연결한다. 펀드 편입과 추종 지수 구성은 구분하며, 비주식 ETF에는 종목을 가정하지 않는다. 비중은 공시 기준일의 스냅샷이며 시세·주가 원인과 별개다.",
  "items": [
    {
      "ticker": "DIA",
      "name_ko": "다우 ETF",
      "tracks": "다우존스 30 지수",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "다우존스 산업평균지수에 포함된 미국 대표 기업 30개의 움직임을 추종하는 ETF다.",
      "broadcast_intro": "다우존스 산업평균지수에 포함된 미국 대표 기업 30개의 움직임을 추종하는 ETF다. 주요 편입 종목은 골드만삭스, 캐터필러, 암젠, 마이크로소프트, 비자 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "GS",
          "name_ko": "골드만삭스",
          "weight_pct": 9.79
        },
        {
          "ticker": "CAT",
          "name_ko": "캐터필러",
          "weight_pct": 6.94
        },
        {
          "ticker": "AMGN",
          "name_ko": "암젠",
          "weight_pct": 5.61
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 5.47
        },
        {
          "ticker": "V",
          "name_ko": "비자",
          "weight_pct": 5.16
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-dow-jones-industrial-average-etf-trust-dia",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-dow-jones-industrial-average-etf-trust-dia"
    },
    {
      "ticker": "GLD",
      "name_ko": "금 ETF",
      "tracks": "금 가격",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "commodity_market"
      ],
      "intro": "실물 금을 보유하며 금 가격의 움직임을 반영하는 상장상품이다.",
      "broadcast_intro": "실물 금을 보유하며 금 가격의 움직임을 반영하는 상장상품이다.",
      "constituent_basis": "non_equity",
      "constituents_as_of": null,
      "constituents": [],
      "objective_source_url": "https://www.spdrgoldshares.com/usa/gld/",
      "constituents_source_url": "https://www.spdrgoldshares.com/usa/gld/"
    },
    {
      "ticker": "IBIT",
      "name_ko": "비트코인 현물 ETF",
      "tracks": "비트코인 가격",
      "leverage": 1,
      "primary_sector_id": "digital_assets",
      "theme_ids": [
        "bitcoin"
      ],
      "non_industry_labels": [],
      "intro": "비트코인 현물에 투자해 비트코인 가격의 움직임을 반영하는 상장상품이다.",
      "broadcast_intro": "비트코인 현물에 투자해 비트코인 가격의 움직임을 반영하는 상장상품이다.",
      "constituent_basis": "non_equity",
      "constituents_as_of": null,
      "constituents": [],
      "objective_source_url": "https://www.ishares.com/us/products/333011/ishares-bitcoin-trust",
      "constituents_source_url": "https://www.ishares.com/us/products/333011/ishares-bitcoin-trust"
    },
    {
      "ticker": "IWM",
      "name_ko": "러셀2000 ETF",
      "tracks": "러셀2000 지수",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "미국 소형주로 구성된 러셀 2000 지수를 추종하는 ETF다.",
      "broadcast_intro": "미국 소형주로 구성된 러셀 2000 지수를 추종하는 ETF다. 주요 편입 종목은 알커메스, TG 테라퓨틱스, 케어트러스트 리츠, 브링커 인터내셔널, 트랜스오션 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "ALKS",
          "name_ko": "알커메스",
          "weight_pct": 0.4
        },
        {
          "ticker": "TGTX",
          "name_ko": "TG 테라퓨틱스",
          "weight_pct": 0.34
        },
        {
          "ticker": "CTRE",
          "name_ko": "케어트러스트 리츠",
          "weight_pct": 0.33
        },
        {
          "ticker": "EAT",
          "name_ko": "브링커 인터내셔널",
          "weight_pct": 0.33
        },
        {
          "ticker": "RIG",
          "name_ko": "트랜스오션",
          "weight_pct": 0.33
        }
      ],
      "objective_source_url": "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf",
      "constituents_source_url": "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf"
    },
    {
      "ticker": "NVDL",
      "name_ko": "엔비디아 2배",
      "tracks": "엔비디아 주가",
      "leverage": 2,
      "primary_sector_id": "semiconductor",
      "theme_ids": [],
      "non_industry_labels": [],
      "intro": "엔비디아 주식의 하루 수익률 2배를 목표로 하는 레버리지 ETF다.",
      "broadcast_intro": "엔비디아 주식의 하루 수익률 2배를 목표로 하는 레버리지 ETF다.",
      "constituent_basis": "single_stock",
      "constituents_as_of": null,
      "constituents": [
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": null
        }
      ],
      "objective_source_url": "https://graniteshares.com/etfs/nvdl/",
      "constituents_source_url": "https://graniteshares.com/etfs/nvdl/",
      "underlying_ticker": "NVDA",
      "daily_target": true
    },
    {
      "ticker": "QQQ",
      "name_ko": "나스닥100 ETF",
      "tracks": "나스닥100 지수",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "나스닥에 상장된 대형 비금융 기업 100개로 구성된 나스닥 100 지수를 추종하는 ETF다.",
      "broadcast_intro": "나스닥에 상장된 대형 비금융 기업 100개로 구성된 나스닥 100 지수를 추종하는 ETF다. 주요 편입 종목은 애플, 마이크로소프트, 엔비디아, 아마존, 마이크론 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-14",
      "constituents": [
        {
          "ticker": "AAPL",
          "name_ko": "애플",
          "weight_pct": 8.63
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 5.65
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 5.3
        },
        {
          "ticker": "AMZN",
          "name_ko": "아마존",
          "weight_pct": 4.85
        },
        {
          "ticker": "MU",
          "name_ko": "마이크론",
          "weight_pct": 4.1
        },
        {
          "ticker": "META",
          "name_ko": "메타",
          "weight_pct": 3.49
        },
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": 3.38
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 3.27
        },
        {
          "ticker": "SPCX",
          "name_ko": "스페이스X",
          "weight_pct": 3.09
        },
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 2.94
        }
      ],
      "objective_source_url": "https://www.invesco.com/us/en/insights/nasdaq-100-reconstitution-2026.html",
      "constituents_source_url": "https://www.invesco.com/us/en/insights/nasdaq-100-reconstitution-2026.html"
    },
    {
      "ticker": "SLV",
      "name_ko": "은 ETF",
      "tracks": "은 가격",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "commodity_market"
      ],
      "intro": "실물 은을 보유하며 은 가격의 움직임을 반영하는 상장상품이다.",
      "broadcast_intro": "실물 은을 보유하며 은 가격의 움직임을 반영하는 상장상품이다.",
      "constituent_basis": "non_equity",
      "constituents_as_of": null,
      "constituents": [],
      "objective_source_url": "https://www.ishares.com/us/products/239855/ishares-silver-trust",
      "constituents_source_url": "https://www.ishares.com/us/products/239855/ishares-silver-trust"
    },
    {
      "ticker": "SOXL",
      "name_ko": "반도체 3배",
      "tracks": "ICE 반도체 지수",
      "leverage": 3,
      "primary_sector_id": "semiconductor",
      "theme_ids": [],
      "non_industry_labels": [],
      "intro": "미국 증시에 상장된 주요 반도체 기업의 NYSE 반도체 지수 하루 수익률 3배를 목표로 하는 ETF다.",
      "broadcast_intro": "미국 증시에 상장된 주요 반도체 기업의 NYSE 반도체 지수 하루 수익률 3배를 목표로 하는 ETF다. 추종 지수의 주요 구성 종목은 인텔, AMD, 마이크론, 엔비디아, 브로드컴 등이다.",
      "constituent_basis": "index_constituents",
      "constituents_as_of": "2026-09-30",
      "constituents": [
        {
          "ticker": "INTC",
          "name_ko": "인텔",
          "weight_pct": 9.61
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 9.29
        },
        {
          "ticker": "MU",
          "name_ko": "마이크론",
          "weight_pct": 7.95
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 7.4
        },
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 6.78
        },
        {
          "ticker": "MRVL",
          "name_ko": "마벨 테크놀로지",
          "weight_pct": 4.46
        },
        {
          "ticker": "AMAT",
          "name_ko": "어플라이드 머티어리얼즈",
          "weight_pct": 3.99
        },
        {
          "ticker": "KLAC",
          "name_ko": "KLA",
          "weight_pct": 3.97
        },
        {
          "ticker": "ADI",
          "name_ko": "아날로그 디바이시스",
          "weight_pct": 3.92
        },
        {
          "ticker": "LRCX",
          "name_ko": "램리서치",
          "weight_pct": 3.9
        }
      ],
      "objective_source_url": "https://www.direxion.com/product/daily-semiconductor-bull-bear-3x-etfs",
      "constituents_source_url": "https://www.direxion.com/product/daily-semiconductor-bull-bear-3x-etfs",
      "reference_etf": "SOXX",
      "daily_target": true
    },
    {
      "ticker": "SOXS",
      "name_ko": "반도체 -3배",
      "tracks": "ICE 반도체 지수",
      "leverage": -3,
      "primary_sector_id": "semiconductor",
      "theme_ids": [],
      "non_industry_labels": [],
      "intro": "NYSE 반도체 지수의 하루 수익률과 반대 방향으로 3배 수익률을 목표로 하는 인버스 ETF다.",
      "broadcast_intro": "NYSE 반도체 지수의 하루 수익률과 반대 방향으로 3배 수익률을 목표로 하는 인버스 ETF다. 추종 지수의 주요 구성 종목은 인텔, AMD, 마이크론, 엔비디아, 브로드컴 등이다.",
      "constituent_basis": "index_constituents",
      "constituents_as_of": "2026-09-30",
      "constituents": [
        {
          "ticker": "INTC",
          "name_ko": "인텔",
          "weight_pct": 9.61
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 9.29
        },
        {
          "ticker": "MU",
          "name_ko": "마이크론",
          "weight_pct": 7.95
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 7.4
        },
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 6.78
        },
        {
          "ticker": "MRVL",
          "name_ko": "마벨 테크놀로지",
          "weight_pct": 4.46
        },
        {
          "ticker": "AMAT",
          "name_ko": "어플라이드 머티어리얼즈",
          "weight_pct": 3.99
        },
        {
          "ticker": "KLAC",
          "name_ko": "KLA",
          "weight_pct": 3.97
        },
        {
          "ticker": "ADI",
          "name_ko": "아날로그 디바이시스",
          "weight_pct": 3.92
        },
        {
          "ticker": "LRCX",
          "name_ko": "램리서치",
          "weight_pct": 3.9
        }
      ],
      "objective_source_url": "https://www.direxion.com/product/daily-semiconductor-bull-bear-3x-etfs",
      "constituents_source_url": "https://www.direxion.com/product/daily-semiconductor-bull-bear-3x-etfs",
      "reference_etf": "SOXX",
      "daily_target": true
    },
    {
      "ticker": "SOXX",
      "name_ko": "반도체 ETF",
      "tracks": "ICE 반도체 지수",
      "leverage": 1,
      "primary_sector_id": "semiconductor",
      "theme_ids": [],
      "non_industry_labels": [],
      "intro": "미국 증시에 상장된 반도체 및 반도체 장비 기업으로 구성된 NYSE 반도체 지수를 추종하는 ETF다.",
      "broadcast_intro": "미국 증시에 상장된 반도체 및 반도체 장비 기업으로 구성된 NYSE 반도체 지수를 추종하는 ETF다. 주요 편입 종목은 브로드컴, AMD, 마이크론, 인텔, 엔비디아 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-18",
      "constituents": [
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 8.95
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 8.89
        },
        {
          "ticker": "MU",
          "name_ko": "마이크론",
          "weight_pct": 8.66
        },
        {
          "ticker": "INTC",
          "name_ko": "인텔",
          "weight_pct": 7.37
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 6.87
        },
        {
          "ticker": "MRVL",
          "name_ko": "마벨 테크놀로지",
          "weight_pct": 4.48
        },
        {
          "ticker": "MPWR",
          "name_ko": "모놀리식 파워 시스템즈",
          "weight_pct": 4.34
        },
        {
          "ticker": "TXN",
          "name_ko": "텍사스 인스트루먼트",
          "weight_pct": 3.92
        },
        {
          "ticker": "NXPI",
          "name_ko": "NXP 반도체",
          "weight_pct": 3.9
        },
        {
          "ticker": "ADI",
          "name_ko": "아날로그 디바이시스",
          "weight_pct": 3.89
        }
      ],
      "objective_source_url": "https://www.ishares.com/us/products/239705/ishares-semiconductor-etf",
      "constituents_source_url": "https://www.ishares.com/us/products/239705/ishares-semiconductor-etf"
    },
    {
      "ticker": "SPXL",
      "name_ko": "S&P500 3배",
      "tracks": "S&P500 지수",
      "leverage": 3,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "S&P 500 지수의 하루 수익률 3배를 목표로 하는 레버리지 ETF다.",
      "broadcast_intro": "S&P 500 지수의 하루 수익률 3배를 목표로 하는 레버리지 ETF다. 추종 지수의 주요 구성 종목은 애플, 엔비디아, 마이크로소프트, 아마존, 브로드컴 등이다.",
      "constituent_basis": "index_constituents",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "AAPL",
          "name_ko": "애플",
          "weight_pct": 7.85
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 5.38
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 5.38
        },
        {
          "ticker": "AMZN",
          "name_ko": "아마존",
          "weight_pct": 4.19
        },
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 3.01
        },
        {
          "ticker": "GOOGL",
          "name_ko": "알파벳 A",
          "weight_pct": 2.7
        },
        {
          "ticker": "META",
          "name_ko": "메타",
          "weight_pct": 2.53
        },
        {
          "ticker": "GOOG",
          "name_ko": "알파벳 C",
          "weight_pct": 2.17
        },
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": 1.74
        },
        {
          "ticker": "BRK.B",
          "name_ko": "버크셔 해서웨이 B",
          "weight_pct": 1.69
        }
      ],
      "objective_source_url": "https://www.direxion.com/product/daily-sp-500-bull-bear-3x-etfs",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy",
      "reference_etf": "SPY",
      "daily_target": true
    },
    {
      "ticker": "SPY",
      "name_ko": "S&P500 ETF",
      "tracks": "S&P500 지수",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "미국 대형주 500개로 구성된 S&P 500 지수를 추종하는 ETF다.",
      "broadcast_intro": "미국 대형주 500개로 구성된 S&P 500 지수를 추종하는 ETF다. 주요 편입 종목은 애플, 엔비디아, 마이크로소프트, 아마존, 브로드컴 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "AAPL",
          "name_ko": "애플",
          "weight_pct": 7.85
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 5.38
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 5.38
        },
        {
          "ticker": "AMZN",
          "name_ko": "아마존",
          "weight_pct": 4.19
        },
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 3.01
        },
        {
          "ticker": "GOOGL",
          "name_ko": "알파벳 A",
          "weight_pct": 2.7
        },
        {
          "ticker": "META",
          "name_ko": "메타",
          "weight_pct": 2.53
        },
        {
          "ticker": "GOOG",
          "name_ko": "알파벳 C",
          "weight_pct": 2.17
        },
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": 1.74
        },
        {
          "ticker": "BRK.B",
          "name_ko": "버크셔 해서웨이 B",
          "weight_pct": 1.69
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy"
    },
    {
      "ticker": "SQQQ",
      "name_ko": "나스닥100 -3배",
      "tracks": "나스닥100 지수",
      "leverage": -3,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "나스닥 100 지수의 하루 수익률과 반대 방향으로 3배 수익률을 목표로 하는 인버스 ETF다.",
      "broadcast_intro": "나스닥 100 지수의 하루 수익률과 반대 방향으로 3배 수익률을 목표로 하는 인버스 ETF다. 추종 지수의 주요 구성 종목은 엔비디아, 애플, 마이크로소프트, 마이크론, AMD 등이다.",
      "constituent_basis": "index_constituents",
      "constituents_as_of": "2026-09-30",
      "constituents": [
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 8.36
        },
        {
          "ticker": "AAPL",
          "name_ko": "애플",
          "weight_pct": 7.38
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 5.78
        },
        {
          "ticker": "MU",
          "name_ko": "마이크론",
          "weight_pct": 5.04
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 4.19
        },
        {
          "ticker": "AMZN",
          "name_ko": "아마존",
          "weight_pct": 4.08
        },
        {
          "ticker": "META",
          "name_ko": "메타",
          "weight_pct": 3.27
        },
        {
          "ticker": "GOOGL",
          "name_ko": "알파벳 A",
          "weight_pct": 3.07
        },
        {
          "ticker": "GOOG",
          "name_ko": "알파벳 C",
          "weight_pct": 2.86
        },
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": 2.83
        }
      ],
      "objective_source_url": "https://www.proshares.com/our-etfs/leveraged-and-inverse/sqqq",
      "constituents_source_url": "https://www.proshares.com/globalassets/proshares/fact-sheet/prosharesfactsheetTQQQ.pdf",
      "reference_etf": "QQQ",
      "daily_target": true
    },
    {
      "ticker": "TLT",
      "name_ko": "미국 장기국채 ETF",
      "tracks": "미국 20년 이상 국채",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "rates"
      ],
      "intro": "잔존 만기 20년 이상 미국 국채 지수를 추종하는 ETF다.",
      "broadcast_intro": "잔존 만기 20년 이상 미국 국채 지수를 추종하는 ETF다.",
      "constituent_basis": "non_equity",
      "constituents_as_of": null,
      "constituents": [],
      "objective_source_url": "https://www.ishares.com/us/products/239454/ishares-20-year-treasury-bond-etf",
      "constituents_source_url": "https://www.ishares.com/us/products/239454/ishares-20-year-treasury-bond-etf"
    },
    {
      "ticker": "TQQQ",
      "name_ko": "나스닥100 3배",
      "tracks": "나스닥100 지수",
      "leverage": 3,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [
        "equity_index"
      ],
      "intro": "나스닥 100 지수의 하루 수익률 3배를 목표로 하는 레버리지 ETF다.",
      "broadcast_intro": "나스닥 100 지수의 하루 수익률 3배를 목표로 하는 레버리지 ETF다. 추종 지수의 주요 구성 종목은 엔비디아, 애플, 마이크로소프트, 마이크론, AMD 등이다.",
      "constituent_basis": "index_constituents",
      "constituents_as_of": "2026-09-30",
      "constituents": [
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 8.36
        },
        {
          "ticker": "AAPL",
          "name_ko": "애플",
          "weight_pct": 7.38
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 5.78
        },
        {
          "ticker": "MU",
          "name_ko": "마이크론",
          "weight_pct": 5.04
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 4.19
        },
        {
          "ticker": "AMZN",
          "name_ko": "아마존",
          "weight_pct": 4.08
        },
        {
          "ticker": "META",
          "name_ko": "메타",
          "weight_pct": 3.27
        },
        {
          "ticker": "GOOGL",
          "name_ko": "알파벳 A",
          "weight_pct": 3.07
        },
        {
          "ticker": "GOOG",
          "name_ko": "알파벳 C",
          "weight_pct": 2.86
        },
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": 2.83
        }
      ],
      "objective_source_url": "https://www.proshares.com/our-etfs/leveraged-and-inverse/tqqq",
      "constituents_source_url": "https://www.proshares.com/globalassets/proshares/fact-sheet/prosharesfactsheetTQQQ.pdf",
      "reference_etf": "QQQ",
      "daily_target": true
    },
    {
      "ticker": "TSLL",
      "name_ko": "테슬라 2배",
      "tracks": "테슬라 주가",
      "leverage": 2,
      "primary_sector_id": "automotive",
      "theme_ids": [],
      "non_industry_labels": [],
      "intro": "테슬라 주식의 하루 수익률 2배를 목표로 하는 레버리지 ETF다.",
      "broadcast_intro": "테슬라 주식의 하루 수익률 2배를 목표로 하는 레버리지 ETF다.",
      "constituent_basis": "single_stock",
      "constituents_as_of": null,
      "constituents": [
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": null
        }
      ],
      "objective_source_url": "https://www.direxion.com/product/daily-tsla-bull-and-bear-leveraged-single-stock-etfs",
      "constituents_source_url": "https://www.direxion.com/product/daily-tsla-bull-and-bear-leveraged-single-stock-etfs",
      "underlying_ticker": "TSLA",
      "daily_target": true
    },
    {
      "ticker": "XBI",
      "name_ko": "바이오 ETF",
      "tracks": "S&P 바이오 지수",
      "leverage": 1,
      "primary_sector_id": "biopharma",
      "theme_ids": [],
      "non_industry_labels": [],
      "intro": "미국 바이오테크 기업에 분산 투자하는 S&P 바이오테크 산업 지수 추종 ETF다.",
      "broadcast_intro": "미국 바이오테크 기업에 분산 투자하는 S&P 바이오테크 산업 지수 추종 ETF다. 주요 편입 종목은 알커메스, 트위스트 바이오사이언스, 오루카 테라퓨틱스, 나테라, 리듬 파마슈티컬스 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "ALKS",
          "name_ko": "알커메스",
          "weight_pct": 1.8
        },
        {
          "ticker": "TWST",
          "name_ko": "트위스트 바이오사이언스",
          "weight_pct": 1.77
        },
        {
          "ticker": "ORKA",
          "name_ko": "오루카 테라퓨틱스",
          "weight_pct": 1.74
        },
        {
          "ticker": "NTRA",
          "name_ko": "나테라",
          "weight_pct": 1.54
        },
        {
          "ticker": "RYTM",
          "name_ko": "리듬 파마슈티컬스",
          "weight_pct": 1.47
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-biotech-etf-xbi",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-biotech-etf-xbi"
    },
    {
      "ticker": "XLB",
      "name_ko": "소재 섹터 ETF",
      "tracks": "S&P500 Materials",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Materials",
      "intro": "S&P 500 내 화학·금속·광업·건설자재 등 소재 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 화학·금속·광업·건설자재 등 소재 기업에 투자하는 ETF다. 주요 편입 종목은 린데, 뉴몬트, 뉴코, 마틴 마리에타 머티리얼스, 셔윈윌리엄스 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "LIN",
          "name_ko": "린데",
          "weight_pct": 13.82
        },
        {
          "ticker": "NEM",
          "name_ko": "뉴몬트",
          "weight_pct": 6.67
        },
        {
          "ticker": "NUE",
          "name_ko": "뉴코",
          "weight_pct": 4.72
        },
        {
          "ticker": "MLM",
          "name_ko": "마틴 마리에타 머티리얼스",
          "weight_pct": 4.67
        },
        {
          "ticker": "SHW",
          "name_ko": "셔윈윌리엄스",
          "weight_pct": 4.64
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-materials-select-sector-spdr-etf-xlb",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-materials-select-sector-spdr-etf-xlb"
    },
    {
      "ticker": "XLC",
      "name_ko": "커뮤니케이션 섹터 ETF",
      "tracks": "S&P500 Communication Services",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Communication Services",
      "intro": "S&P 500 내 통신·인터넷 미디어·엔터테인먼트 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 통신·인터넷 미디어·엔터테인먼트 기업에 투자하는 ETF다. 주요 편입 종목은 메타, 알파벳, 앱러빈, AT&T, 넷플릭스 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "META",
          "name_ko": "메타",
          "weight_pct": 24.52
        },
        {
          "ticker": "GOOGL",
          "name_ko": "알파벳 A",
          "weight_pct": 12.58
        },
        {
          "ticker": "GOOG",
          "name_ko": "알파벳 C",
          "weight_pct": 10.1
        },
        {
          "ticker": "APP",
          "name_ko": "앱러빈",
          "weight_pct": 4.91
        },
        {
          "ticker": "T",
          "name_ko": "AT&T",
          "weight_pct": 4.56
        },
        {
          "ticker": "NFLX",
          "name_ko": "넷플릭스",
          "weight_pct": 4.55
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-communication-services-select-sector-spdr-etf-xlc",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-communication-services-select-sector-spdr-etf-xlc"
    },
    {
      "ticker": "XLE",
      "name_ko": "에너지 섹터 ETF",
      "tracks": "S&P500 에너지",
      "leverage": 1,
      "primary_sector_id": "oil_gas",
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Energy",
      "intro": "S&P 500 내 석유·천연가스 생산과 정유·에너지 서비스 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 석유·천연가스 생산과 정유·에너지 서비스 기업에 투자하는 ETF다. 주요 편입 종목은 엑손모빌, 셰브론, 코노코필립스, 발레로 에너지, 윌리엄스 컴퍼니즈 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "XOM",
          "name_ko": "엑손모빌",
          "weight_pct": 22.56
        },
        {
          "ticker": "CVX",
          "name_ko": "셰브론",
          "weight_pct": 17.79
        },
        {
          "ticker": "COP",
          "name_ko": "코노코필립스",
          "weight_pct": 6.93
        },
        {
          "ticker": "VLO",
          "name_ko": "발레로 에너지",
          "weight_pct": 4.8
        },
        {
          "ticker": "WMB",
          "name_ko": "윌리엄스 컴퍼니즈",
          "weight_pct": 4.65
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-energy-select-sector-spdr-etf-xle",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-energy-select-sector-spdr-etf-xle"
    },
    {
      "ticker": "XLF",
      "name_ko": "금융 섹터 ETF",
      "tracks": "S&P500 금융",
      "leverage": 1,
      "primary_sector_id": "finance",
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Financials",
      "intro": "S&P 500 내 은행·보험·결제·자산운용 등 금융 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 은행·보험·결제·자산운용 등 금융 기업에 투자하는 ETF다. 주요 편입 종목은 버크셔 해서웨이 B, JP모건, 비자, 마스터카드, 뱅크오브아메리카 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "BRK.B",
          "name_ko": "버크셔 해서웨이 B",
          "weight_pct": 13.82
        },
        {
          "ticker": "JPM",
          "name_ko": "JP모건",
          "weight_pct": 10.51
        },
        {
          "ticker": "V",
          "name_ko": "비자",
          "weight_pct": 9.66
        },
        {
          "ticker": "MA",
          "name_ko": "마스터카드",
          "weight_pct": 6.86
        },
        {
          "ticker": "BAC",
          "name_ko": "뱅크오브아메리카",
          "weight_pct": 3.89
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-financial-select-sector-spdr-etf-xlf",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-financial-select-sector-spdr-etf-xlf"
    },
    {
      "ticker": "XLI",
      "name_ko": "산업재 섹터 ETF",
      "tracks": "S&P500 Industrials",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Industrials",
      "intro": "S&P 500 내 항공우주·방산·기계·운송 등 산업재 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 항공우주·방산·기계·운송 등 산업재 기업에 투자하는 ETF다. 주요 편입 종목은 GE 에어로스페이스, RTX, 캐터필러, GE 버노바, 유니언 퍼시픽 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "GE",
          "name_ko": "GE 에어로스페이스",
          "weight_pct": 6.82
        },
        {
          "ticker": "RTX",
          "name_ko": "RTX",
          "weight_pct": 5.24
        },
        {
          "ticker": "CAT",
          "name_ko": "캐터필러",
          "weight_pct": 5.03
        },
        {
          "ticker": "GEV",
          "name_ko": "GE 버노바",
          "weight_pct": 4.11
        },
        {
          "ticker": "UNP",
          "name_ko": "유니언 퍼시픽",
          "weight_pct": 3.17
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-industrial-select-sector-spdr-etf-xli",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-industrial-select-sector-spdr-etf-xli"
    },
    {
      "ticker": "XLK",
      "name_ko": "정보기술 섹터 ETF",
      "tracks": "S&P500 Information Technology",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Information Technology",
      "intro": "S&P 500 내 반도체·전자기기·소프트웨어 등 정보기술 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 반도체·전자기기·소프트웨어 등 정보기술 기업에 투자하는 ETF다. 주요 편입 종목은 애플, 엔비디아, 마이크로소프트, 브로드컴, AMD 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "AAPL",
          "name_ko": "애플",
          "weight_pct": 16.08
        },
        {
          "ticker": "NVDA",
          "name_ko": "엔비디아",
          "weight_pct": 11.03
        },
        {
          "ticker": "MSFT",
          "name_ko": "마이크로소프트",
          "weight_pct": 11.02
        },
        {
          "ticker": "AVGO",
          "name_ko": "브로드컴",
          "weight_pct": 6.17
        },
        {
          "ticker": "AMD",
          "name_ko": "AMD",
          "weight_pct": 4.94
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-technology-select-sector-spdr-etf-xlk",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-technology-select-sector-spdr-etf-xlk"
    },
    {
      "ticker": "XLP",
      "name_ko": "필수소비재 섹터 ETF",
      "tracks": "S&P500 Consumer Staples",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Consumer Staples",
      "intro": "S&P 500 내 생활용품·식음료·필수 소비재 유통 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 생활용품·식음료·필수 소비재 유통 기업에 투자하는 ETF다. 주요 편입 종목은 월마트, 코스트코, 프록터앤갬블, 코카콜라, 필립모리스 인터내셔널 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "WMT",
          "name_ko": "월마트",
          "weight_pct": 10.94
        },
        {
          "ticker": "COST",
          "name_ko": "코스트코",
          "weight_pct": 9.24
        },
        {
          "ticker": "PG",
          "name_ko": "프록터앤갬블",
          "weight_pct": 8.12
        },
        {
          "ticker": "KO",
          "name_ko": "코카콜라",
          "weight_pct": 7.27
        },
        {
          "ticker": "PM",
          "name_ko": "필립모리스 인터내셔널",
          "weight_pct": 5.7
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-consumer-staples-select-sector-spdr-etf-xlp",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-consumer-staples-select-sector-spdr-etf-xlp"
    },
    {
      "ticker": "XLRE",
      "name_ko": "부동산 섹터 ETF",
      "tracks": "S&P500 부동산",
      "leverage": 1,
      "primary_sector_id": "real_estate",
      "theme_ids": [
        "reit"
      ],
      "non_industry_labels": [],
      "gics_sector": "Real Estate",
      "intro": "S&P 500 내 리츠와 부동산 관리·개발 관련 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 리츠와 부동산 관리·개발 관련 기업에 투자하는 ETF다. 주요 편입 종목은 웰타워, 프롤로지스, 에퀴닉스, 아메리칸 타워, 사이먼 프로퍼티 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "WELL",
          "name_ko": "웰타워",
          "weight_pct": 13.29
        },
        {
          "ticker": "PLD",
          "name_ko": "프롤로지스",
          "weight_pct": 8.68
        },
        {
          "ticker": "EQIX",
          "name_ko": "에퀴닉스",
          "weight_pct": 7.4
        },
        {
          "ticker": "AMT",
          "name_ko": "아메리칸 타워",
          "weight_pct": 6.55
        },
        {
          "ticker": "SPG",
          "name_ko": "사이먼 프로퍼티",
          "weight_pct": 5.02
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-real-estate-select-sector-spdr-etf-xlre",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-real-estate-select-sector-spdr-etf-xlre"
    },
    {
      "ticker": "XLU",
      "name_ko": "유틸리티 섹터 ETF",
      "tracks": "S&P500 유틸리티",
      "leverage": 1,
      "primary_sector_id": "power",
      "theme_ids": [
        "electric_utility"
      ],
      "non_industry_labels": [],
      "gics_sector": "Utilities",
      "intro": "S&P 500 내 전력·가스·수도 등 유틸리티 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 전력·가스·수도 등 유틸리티 기업에 투자하는 ETF다. 주요 편입 종목은 넥스트에라 에너지, 서던 컴퍼니, 듀크 에너지, 콘스텔레이션 에너지, 아메리칸 일렉트릭 파워 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "NEE",
          "name_ko": "넥스트에라 에너지",
          "weight_pct": 12.78
        },
        {
          "ticker": "SO",
          "name_ko": "서던 컴퍼니",
          "weight_pct": 7.95
        },
        {
          "ticker": "DUK",
          "name_ko": "듀크 에너지",
          "weight_pct": 7.26
        },
        {
          "ticker": "CEG",
          "name_ko": "콘스텔레이션 에너지",
          "weight_pct": 6.8
        },
        {
          "ticker": "AEP",
          "name_ko": "아메리칸 일렉트릭 파워",
          "weight_pct": 5
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-utilities-select-sector-spdr-etf-xlu",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-utilities-select-sector-spdr-etf-xlu"
    },
    {
      "ticker": "XLV",
      "name_ko": "헬스케어 섹터 ETF",
      "tracks": "S&P500 Health Care",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Health Care",
      "intro": "S&P 500 내 제약·바이오·의료기기 및 의료서비스 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 제약·바이오·의료기기 및 의료서비스 기업에 투자하는 ETF다. 주요 편입 종목은 일라이릴리, 존슨앤드존슨, 애브비, 머크, 유나이티드헬스 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "LLY",
          "name_ko": "일라이릴리",
          "weight_pct": 16.24
        },
        {
          "ticker": "JNJ",
          "name_ko": "존슨앤드존슨",
          "weight_pct": 9.46
        },
        {
          "ticker": "ABBV",
          "name_ko": "애브비",
          "weight_pct": 7.85
        },
        {
          "ticker": "MRK",
          "name_ko": "머크",
          "weight_pct": 5.18
        },
        {
          "ticker": "UNH",
          "name_ko": "유나이티드헬스",
          "weight_pct": 4.83
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-health-care-select-sector-spdr-etf-xlv",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-health-care-select-sector-spdr-etf-xlv"
    },
    {
      "ticker": "XLY",
      "name_ko": "경기소비재 섹터 ETF",
      "tracks": "S&P500 Consumer Discretionary",
      "leverage": 1,
      "primary_sector_id": null,
      "theme_ids": [],
      "non_industry_labels": [],
      "gics_sector": "Consumer Discretionary",
      "intro": "S&P 500 내 자동차·온라인쇼핑·외식 등 경기소비재 기업에 투자하는 ETF다.",
      "broadcast_intro": "S&P 500 내 자동차·온라인쇼핑·외식 등 경기소비재 기업에 투자하는 ETF다. 주요 편입 종목은 아마존, 테슬라, 홈디포, 맥도날드, TJX 컴퍼니즈 등이다.",
      "constituent_basis": "fund_holdings",
      "constituents_as_of": "2026-12-21",
      "constituents": [
        {
          "ticker": "AMZN",
          "name_ko": "아마존",
          "weight_pct": 23.82
        },
        {
          "ticker": "TSLA",
          "name_ko": "테슬라",
          "weight_pct": 18.17
        },
        {
          "ticker": "HD",
          "name_ko": "홈디포",
          "weight_pct": 5.38
        },
        {
          "ticker": "MCD",
          "name_ko": "맥도날드",
          "weight_pct": 4.44
        },
        {
          "ticker": "TJX",
          "name_ko": "TJX 컴퍼니즈",
          "weight_pct": 3.84
        }
      ],
      "objective_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-consumer-discretionary-select-sector-spdr-etf-xly",
      "constituents_source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-consumer-discretionary-select-sector-spdr-etf-xly"
    }
  ]
};
export const US_ETF_INTROS = Object.freeze(Object.fromEntries(US_ETF_REGISTRY.items.map(row => [row.ticker, row.broadcast_intro])));
