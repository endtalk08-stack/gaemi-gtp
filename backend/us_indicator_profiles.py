"""Registered U.S. indicator explanations; reused for monthly/yearly and release editions. No AI calls. Sources kept with each fact."""
import re

PROFILES = {
    "Non Farm Payrolls": ("비농업 고용은 농업을 제외한 미국 사업장의 일자리 증감을 집계해 고용시장 흐름을 보여주는 지표다.", "https://www.bls.gov/ces/"),
    "Unemployment Rate": ("실업률은 경제활동인구 중 일자리를 구하고 있지만 취업하지 못한 사람의 비율이다.", "https://www.bls.gov/cps/"),
    "Average Hourly Earnings": ("시간당 평균임금은 민간 비농업 근로자의 시간당 평균 급여 변화를 보여주며 임금과 물가 압력을 파악하는 데 활용된다.", "https://www.bls.gov/ces/"),
    "Participation Rate": ("경제활동참가율은 생산가능인구 중 취업자와 적극적으로 구직하는 사람의 비율을 나타낸다.", "https://www.bls.gov/cps/"),
    "ADP Employment Change": ("ADP 민간고용은 민간기업의 급여 데이터를 토대로 미국 민간 부문의 고용 증감을 추정한다.", "https://adpemploymentreport.com/"),
    "Initial Jobless Claims": ("신규 실업수당 청구는 일정 기간 처음 실업급여를 신청한 사람의 수로 고용시장 변화를 빠르게 보여준다.", "https://oui.doleta.gov/unemploy/claims.asp"),
    "Continuing Jobless Claims": ("연속 실업수당 청구는 실업급여를 계속 청구하는 건수로 재취업 여건을 살피는 데 활용된다.", "https://oui.doleta.gov/unemploy/claims.asp"),
    "JOLTs Job Openings": ("JOLTs 구인건수는 미국 사업장이 채용을 위해 열어 둔 일자리 수를 집계해 노동 수요를 보여준다.", "https://www.bls.gov/jlt/"),
    "Nonfarm Productivity": ("비농업 생산성은 노동시간당 비농업 부문의 산출량 변화를 측정해 노동 효율을 보여준다.", "https://www.bls.gov/productivity/"),
    "Unit Labour Costs": ("단위노동비용은 일정량의 산출물을 생산하는 데 드는 노동비용의 변화를 나타낸다.", "https://www.bls.gov/productivity/"),
    "Inflation Rate": ("소비자물가지수는 소비자가 구매하는 상품과 서비스의 가격 변화를 측정하는 대표적인 인플레이션 지표다.", "https://www.bls.gov/cpi/"),
    "Core Inflation Rate": ("근원 소비자물가지수는 가격 변동이 큰 식품과 에너지를 제외한 소비자물가로 기조적인 물가 흐름을 보여준다.", "https://www.bls.gov/cpi/"),
    "PPI": ("생산자물가지수는 미국 생산자가 판매하는 상품과 서비스의 가격 변화를 측정한다.", "https://www.bls.gov/ppi/"),
    "Core PPI": ("근원 생산자물가지수는 식품과 에너지를 제외한 생산자물가의 변화를 보여준다.", "https://www.bls.gov/ppi/"),
    "PCE Price Index": ("개인소비지출 물가지수는 가계가 소비하는 상품과 서비스의 가격 변화를 측정하며 연준이 주로 참고하는 물가지표다.", "https://www.bea.gov/data/personal-consumption-expenditures-price-index"),
    "Core PCE Price Index": ("근원 개인소비지출 물가지수는 식품과 에너지를 제외한 소비지출 물가로 기조적인 인플레이션 흐름을 보여준다.", "https://www.bea.gov/data/personal-consumption-expenditures-price-index-excluding-food-and-energy"),
    "Personal Income": ("개인소득은 임금, 이자·배당, 재산소득과 이전소득 등을 포함한 가계 부문의 소득 흐름을 나타낸다.", "https://www.bea.gov/data/income-saving/personal-income"),
    "Personal Spending": ("개인소비는 미국 가계 등이 소비한 상품과 서비스의 지출 규모를 보여주는 지표다.", "https://www.bea.gov/data/consumer-spending/main"),
    "GDP Growth Rate": ("GDP 성장률은 물가의 영향을 제거한 국내총생산의 변화를 측정해 경제의 성장 속도를 보여준다.", "https://www.bea.gov/data/gdp/gross-domestic-product"),
    "GDP Price Index": ("GDP 물가지수는 미국 내 생산된 최종 상품과 서비스의 가격 변화를 측정한다.", "https://www.bea.gov/news/gdp-release-additional-information"),
    "Retail Sales": ("소매판매는 소매업체와 음식 서비스업체의 판매액을 집계해 소비 지출의 흐름을 파악하는 지표다.", "https://www.census.gov/retail/index.html"),
    "Retail Sales Ex Autos": ("자동차 제외 소매판매는 자동차 및 부품 판매를 제외한 소매판매액의 흐름을 보여준다.", "https://www.census.gov/retail/index.html"),
    "ISM Manufacturing PMI": ("ISM 제조업 PMI는 구매관리자 설문으로 제조업 경기를 측정하며 50을 넘으면 확장, 밑돌면 위축을 의미한다.", "https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports/"),
    "ISM Services PMI": ("ISM 서비스업 PMI는 서비스업 구매관리자 설문을 바탕으로 경기의 확장과 위축을 보여주며 기준선은 50이다.", "https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports/"),
    "S&P Global Manufacturing PMI": ("S&P 글로벌 제조업 PMI는 제조업체 설문을 통해 생산, 주문 등 경기 흐름을 측정하며 50을 기준으로 확장과 위축을 구분한다.", "https://www.pmi.spglobal.com/"),
    "S&P Global Services PMI": ("S&P 글로벌 서비스업 PMI는 서비스업체 설문으로 사업활동의 변화를 측정하며 50을 기준으로 확장과 위축을 구분한다.", "https://www.pmi.spglobal.com/"),
    "S&P Global Composite PMI": ("S&P 글로벌 종합 PMI는 제조업과 서비스업의 사업활동을 종합해 민간경제의 흐름을 보여준다.", "https://www.pmi.spglobal.com/"),
    "Chicago PMI": ("시카고 PMI는 지역 구매관리자 설문을 바탕으로 기업의 생산과 주문 등 경기 활동을 보여주며 50이 기준선이다.", "https://www.chicago-pmi.com/"),
    "Philadelphia Fed Manufacturing Index": ("필라델피아 연은 제조업지수는 해당 지역 제조업체의 경기평가를 설문해 제조업 활동 변화를 보여준다.", "https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos"),
    "NY Empire State Manufacturing Index": ("뉴욕 엠파이어 제조업지수는 뉴욕주 제조업체의 경기 판단을 설문해 제조업 활동의 변화를 보여준다.", "https://www.newyorkfed.org/survey/empire/empiresurvey_overview.html"),
    "Dallas Fed Manufacturing Index": ("댈러스 연은 제조업지수는 텍사스 제조업체의 기업활동을 조사해 지역 제조업 경기의 흐름을 보여준다.", "https://www.dallasfed.org/research/surveys/tmos"),
    "Durable Goods Orders": ("내구재 주문은 장기간 사용되는 제조업 제품에 대한 신규 주문을 집계해 생산과 기업투자의 흐름을 살핀다.", "https://www.census.gov/manufacturing/m3/index.html"),
    "Durable Goods Orders Ex Transp": ("운송장비 제외 내구재 주문은 변동성이 큰 운송장비 주문을 제외한 내구재 수요를 보여준다.", "https://www.census.gov/manufacturing/m3/index.html"),
    "Factory Orders": ("공장 주문은 미국 제조업체가 받은 내구재와 비내구재 신규 주문을 집계해 제조업 수요를 보여준다.", "https://www.census.gov/manufacturing/m3/index.html"),
    "Industrial Production": ("산업생산은 제조업, 광업과 전기·가스 등 공공서비스 부문의 실질 산출량 변화를 측정한다.", "https://www.federalreserve.gov/releases/g17/"),
    "Housing Starts": ("주택착공은 새로 공사를 시작한 주택 수를 나타내 주택 건설경기 흐름을 보여준다.", "https://www.census.gov/construction/nrc/index.html"),
    "Building Permits": ("건축허가는 신규 주택 건설 허가 건수를 집계해 향후 주택 건설 활동을 가늠한다.", "https://www.census.gov/construction/bps/"),
    "New Home Sales": ("신규주택판매는 새 단독주택의 판매계약 건수를 집계해 신규 주택 수요를 보여준다.", "https://www.census.gov/construction/nrs/index.html"),
    "Existing Home Sales": ("기존주택판매는 이미 지어진 주택의 거래 완료 건수를 집계해 주택시장 수요를 보여준다.", "https://www.nar.realtor/research-and-statistics/housing-statistics/existing-home-sales"),
    "Pending Home Sales": ("잠정주택판매는 계약이 체결됐지만 아직 거래가 완료되지 않은 기존 주택의 판매 흐름을 보여준다.", "https://www.nar.realtor/research-and-statistics/housing-statistics/pending-home-sales"),
    "CB Consumer Confidence": ("컨퍼런스보드 소비자신뢰지수는 가계의 현재 경기 평가와 향후 경제 전망을 조사해 소비심리를 보여준다.", "https://www.conference-board.org/topics/consumer-confidence"),
    "Michigan Consumer Sentiment": ("미시간대 소비자심리지수는 가계의 개인 재정과 경제 상황에 대한 평가 및 전망을 조사한 지표다.", "https://data.sca.isr.umich.edu/"),
    "Michigan 1 Year Inflation Expectations": ("미시간대 1년 기대인플레이션은 소비자가 향후 1년간 예상하는 물가 상승률을 조사한 지표다.", "https://data.sca.isr.umich.edu/"),
    "Goods Trade Balance": ("상품수지는 상품 수출액에서 상품 수입액을 뺀 값으로 상품 교역의 흑자와 적자를 보여준다.", "https://www.census.gov/foreign-trade/"),
    "Balance of Trade": ("무역수지는 상품과 서비스의 수출액에서 수입액을 뺀 값으로 대외교역의 균형을 보여준다.", "https://www.bea.gov/data/intl-trade-investment/international-trade-goods-and-services"),
    "Monthly Budget Statement": ("월간 재정수지는 미국 연방정부의 세입과 지출 차이를 집계해 그달의 재정 흑자 또는 적자를 보여준다.", "https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/"),
    "Fed Interest Rate Decision": ("연준 기준금리 결정은 연방공개시장위원회가 정책금리 목표범위를 정하는 통화정책 발표다.", "https://www.federalreserve.gov/monetarypolicy/fomc.htm"),
    "Interest Rate": ("미국 기준금리는 연준이 정하는 연방기금금리 목표범위로 금융시장과 경제의 자금 조달 여건에 영향을 준다.", "https://www.federalreserve.gov/monetarypolicy/fomc.htm"),
    "FOMC Minutes": ("FOMC 의사록은 연준 정책회의의 논의와 정책 판단 내용을 담아 통화정책 방향을 이해하는 데 활용된다.", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    "FOMC Economic Projections": ("FOMC 경제전망은 연준 위원들이 예상하는 경제성장률, 실업률, 인플레이션과 정책금리 경로를 종합한 자료다.", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    "Fed Chair Powell Speech": ("연준 의장 연설은 경제 및 통화정책에 관한 의장의 발언으로 향후 정책 방향을 이해하는 데 활용된다.", "https://www.federalreserve.gov/newsevents.htm"),
    "Fed Press Conference": ("연준 기자회견은 정책회의 이후 연준 의장이 금리 결정의 배경과 경제 전망을 설명하는 자리다.", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    "EIA Crude Oil Stocks Change": ("EIA 원유재고는 미국 상업용 원유재고의 주간 변화를 집계해 원유 수급 상황을 파악하는 지표다.", "https://www.eia.gov/petroleum/supply/weekly/"),
    "2-Year Note Auction": ("미국 2년물 국채 입찰은 재무부가 2년 만기 국채를 발행할 때 투자 수요와 낙찰금리를 보여준다.", "https://treasurydirect.gov/auctions/"),
    "10-Year Note Auction": ("미국 10년물 국채 입찰은 재무부가 10년 만기 국채를 발행할 때 투자 수요와 낙찰금리를 보여준다.", "https://treasurydirect.gov/auctions/"),
    "30-Year Bond Auction": ("미국 30년물 국채 입찰은 장기국채 발행 시 투자 수요와 낙찰금리를 보여주는 일정이다.", "https://treasurydirect.gov/auctions/"),
}

def indicator_key(value):
    value=re.sub(r"\s+", " ",str(value or "")).strip()
    value=re.sub(r" (?:Adv|Flash|Prel|2nd Est|3rd Est|Final)$","",value)
    return re.sub(r" (?:MoM|YoY|QoQ)$","",value)

def indicator_intro(value):
    return PROFILES.get(indicator_key(value), ("",""))[0]
