/* gaemiGTP Widget Catalog — metadata only.
   Shared by central Workspace and right Panel.
   No API, DB, calculation, or rendering logic belongs here.
*/
(function () {
  'use strict';

  window.GaemiGTPWidgetCatalog = Object.freeze({
    'qqq': { title: 'QQQ', icon: 'chart-no-axes-combined', description: '나스닥100 ETF 실시간 시세', defaultPlacement: 'center' },
    'gold': { title: '금', icon: 'chart-no-axes-combined', description: '국제 금 현물 원화 환산 시세', defaultPlacement: 'center' },
    'usdkrw': { title: '달러/원', icon: 'chart-no-axes-combined', description: '미국 달러 원화 환율', defaultPlacement: 'center' },
    'spy': { title: 'SPY', icon: 'chart-no-axes-combined', description: 'S&P 500 ETF 실시간 시세', defaultPlacement: 'center' },
    'dia': { title: 'DIA', icon: 'chart-no-axes-combined', description: '다우 ETF 실시간 시세', defaultPlacement: 'center' },
    'night-futures': { title: '코스피200 야간선물', icon: 'moon-star', description: '야간 선물 흐름', defaultPlacement: 'center' },
    'news-caption': { title: '헤드라인', icon: 'radio-tower', description: '오늘의 주요뉴스 제목이 아래에서 위로 한 줄씩 (방송 자막)', defaultPlacement: 'center' },
    'news-feed': { title: '뉴스', icon: 'newspaper', description: '검색·분류별 뉴스 피드', defaultPlacement: 'center' },
    'schedule': { title: '주요일정', icon: 'calendar-days', description: '경제지표·실적 발표 일정 (발표·예측·이전)', defaultPlacement: 'right' },
    'industry': { title: '업종', icon: 'layout-grid', description: '업종 ETF 등락률 및 시가총액 상위 종목', defaultPlacement: 'center' },
    'trading-value': { title: '거래대금', icon: 'list-ordered', description: '거래대금 TOP 100 순위 (가격 없음)', defaultPlacement: 'left' },
    'dollar-index': { title: 'DXY 달러인덱스', icon: 'chart-no-axes-combined', description: '미국 달러인덱스 실시간 시세', defaultPlacement: 'center' },
    'nasdaq-chart': { title: '나스닥100 차트', icon: 'chart-line', description: '나스닥100 5분 미니 차트 (트레이딩뷰)', defaultPlacement: 'center' },
    'daily-chart': { title: '일봉 차트', icon: 'chart-candlestick', description: '나스닥100 일봉 차트 (트레이딩뷰)', defaultPlacement: 'center' },
    'sox': { title: '필라델피아 반도체지수', icon: 'chart-no-axes-combined', description: 'SOX · 한국투자증권 · 기준일 표시', defaultPlacement: 'center' },
    'btc-usd': { title: '비트코인 달러', icon: 'chart-no-axes-combined', description: 'BTC/USD · Coinbase · 24시간 대비', defaultPlacement: 'center' },
    'btc-krw': { title: '비트코인 원화', icon: 'chart-no-axes-combined', description: 'BTC/KRW · 업비트 · UTC 전일 종가 대비', defaultPlacement: 'center' },
    'us-2y': { title: '미국 2년물', icon: 'chart-no-axes-combined', description: '미국 2년물 국채 금리 (재무부 일간 마감)', defaultPlacement: 'center' },
    'us-10y': { title: '미국 10년물', icon: 'chart-no-axes-combined', description: '미국 10년물 국채 금리 (한투 우선 · 기준일 표시)', defaultPlacement: 'center' },
    'wti': { title: 'WTI 유가', icon: 'chart-no-axes-combined', description: 'WTI 원유 실시간 시세', defaultPlacement: 'center' },
  });
}());
