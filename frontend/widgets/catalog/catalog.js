/* gaemiGTP Widget Catalog — metadata only.
   Shared by central Workspace and right Panel.
   No API, DB, calculation, or rendering logic belongs here.
*/
(function () {
  'use strict';

  const ALL_WIDGETS = Object.freeze({
    'qqq': { title: 'QQQ', icon: 'chart-no-axes-combined', description: '나스닥100 ETF 실시간 시세', defaultPlacement: 'center' },
    'gold': { title: '금', icon: 'chart-no-axes-combined', description: '금 USDT 연동 실시간 시세', defaultPlacement: 'center' },
    'copper': { title: '구리 USDT', icon: 'chart-no-axes-combined', description: '구리 USDT 연동 시세', defaultPlacement: 'center' },
    'usdkrw': { title: '달러/원', icon: 'chart-no-axes-combined', description: '미국 달러 원화 환율', defaultPlacement: 'center' },
    'spy': { title: 'SPY', icon: 'chart-no-axes-combined', description: 'S&P 500 ETF 실시간 시세', defaultPlacement: 'center' },
    'dia': { title: 'DIA', icon: 'chart-no-axes-combined', description: '다우 ETF 실시간 시세', defaultPlacement: 'center' },
    'news-caption': { title: '시장 헤드라인', icon: 'radio-tower', description: '오늘의 주요뉴스 제목이 아래에서 위로 한 줄씩 (방송 자막)', defaultPlacement: 'center' },
    'securities-caption': { title: '종목 헤드라인', icon: 'radio-tower', description: 'Google 뉴스의 증권 기사 제목', defaultPlacement: 'center' },
    'schedule-caption': { title: '일정 헤드라인', icon: 'radio-tower', description: '미국장 마감부터 다음 마감까지의 주요일정을 시간순으로 한 줄씩', defaultPlacement: 'center' },
    'news-feed': { title: '뉴스', icon: 'newspaper', description: '검색·분류별 뉴스 피드', defaultPlacement: 'center' },
    'schedule': { title: '주요일정', icon: 'calendar-days', description: '경제지표·실적 발표 일정 (발표·예측·이전)', defaultPlacement: 'right' },
    'rising-sector': { title: window.GaemiGTPIndustryDisplayNames?'강세·약세 섹터':'강세·약세 업종', icon: 'trending-up', description: 'ETF 섹터 등락률 순위와 대표 종목 3개 순환', defaultPlacement: 'left' },
    'industry': { title: '섹터맵', icon: 'layout-grid', description: '섹터 ETF 등락률 및 시가총액 상위 종목', defaultPlacement: 'center' },
    'kr-popular': { title: '개미인기종목', icon: 'list-ordered', description: '최근 1분 조회순위와 등락률', defaultPlacement: 'right' },
    'trading-value': { title: '거래대금', icon: 'list-ordered', description: '거래대금 TOP 100 순위 (가격 없음)', defaultPlacement: 'left' },
    'dollar-index': { title: 'DXY 달러인덱스', icon: 'chart-no-axes-combined', description: '미국 달러인덱스 실시간 시세', defaultPlacement: 'center' },
    'nasdaq-cfd-chart': { title: '나스닥선물 100', icon: 'chart-line', description: '나스닥100 지수 USDT 무기한 선물 실시간 시세', defaultPlacement: 'left' },
    'skhynix-chart': { title: 'SK하이닉스', icon: 'chart-line', description: 'SK하이닉스 USDT 무기한 선물 실시간 시세', defaultPlacement: 'right', replacedBy: 'kosdaq-index' },
    'kosdaq-index': { title: '코스닥', icon: 'chart-no-axes-combined', description: '기존 국내 지수 시세 · 코스닥', defaultPlacement: 'right' },
    'daily-chart': { title: '일봉 차트', icon: 'chart-candlestick', description: '나스닥100 일봉 차트 (트레이딩뷰)', defaultPlacement: 'right' },
    'sox': { title: 'SOXX USDT', icon: 'chart-no-axes-combined', description: '비트겟 반도체 ETF 연동 무기한 선물 · 한국시간 매일 오전 8시 대비', defaultPlacement: 'center' },
    'btc-usd': { title: 'BTC/USD', icon: 'chart-no-axes-combined', description: '비트코인 달러 시세', defaultPlacement: 'center' },
    'btc-krw': { title: 'BTC/KRW', icon: 'chart-no-axes-combined', description: '비트코인 원화 시세', defaultPlacement: 'center', replacedBy: 'kospi-index' },
    'kospi-index': { title: '코스피', icon: 'chart-no-axes-combined', description: '기존 국내 지수 시세 · 코스피', defaultPlacement: 'center' },
    'us-2y': { title: '미국 2년물', icon: 'chart-no-axes-combined', description: '미국 2년물 국채 금리', defaultPlacement: 'center' },
    'us-10y': { title: '미국 10년물', icon: 'chart-no-axes-combined', description: '미국 10년물 국채 금리', defaultPlacement: 'center' },
    'wti': { title: 'WTI 유가', icon: 'chart-no-axes-combined', description: 'WTI USDT 연동 실시간 시세', defaultPlacement: 'center' },
    'watchlist': { title: '관심종목', icon: 'star', description: '뉴스에서 관심등록한 종목 (뉴스 키워드)', defaultPlacement: 'left' },
  });
  // 뉴스 페이지에만 있는 위젯. 방송 페이지 위젯 목록에는 안 보인다(저장값은 남는다).
  const NEWS_ONLY_WIDGETS = Object.freeze(['watchlist']);

  // 뉴스 페이지(/)에는 주요일정·거래대금·관심종목 위젯만 둔다(이 순서가 왼쪽 "일정" 메뉴의 기본 순서, 민재 2026-12-19).
  // 시세 위젯과 뉴스 위젯은 방송 페이지(/broadcast)에만. 주요일정·거래대금은 두 페이지가 같은 코드·같은 데이터를 쓴다.
  const NEWS_PAGE_WIDGETS = Object.freeze(['schedule', 'watchlist']);
  const path = window.location.pathname;
  const isNewsPage = path === '/' || path === '/index.html';
  window.GaemiGTPPageMode = isNewsPage ? 'news' : 'broadcast';
  // 이 페이지에서 안 보이는 위젯도 저장된 배치는 지우지 않도록 전체 목록을 따로 둔다.
  window.GaemiGTPWidgetCatalogAll = ALL_WIDGETS;
  window.GaemiGTPWidgetCatalog = isNewsPage
    ? Object.freeze(Object.fromEntries(NEWS_PAGE_WIDGETS.map(id => [id, ALL_WIDGETS[id]])))
    : Object.freeze(Object.fromEntries(Object.entries(ALL_WIDGETS).filter(([id]) => !NEWS_ONLY_WIDGETS.includes(id))));
}());
