/* gaemiGTP Widget Catalog — metadata only.
   Shared by central Workspace and right Panel.
   No API, DB, calculation, or rendering logic belongs here.
*/
(function () {
  'use strict';

  window.GaemiGTPWidgetCatalog = Object.freeze({
    'qqq': { title: 'QQQ', icon: 'chart-no-axes-combined', description: '나스닥100 ETF 실시간 시세', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'gold': { title: '금', icon: 'chart-no-axes-combined', description: '국제 금 현물 원화 환산 시세', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'usdkrw': { title: '달러/원', icon: 'chart-no-axes-combined', description: '미국 달러 원화 환율', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'spy': { title: 'SPY', icon: 'chart-no-axes-combined', description: 'S&P 500 ETF 실시간 시세', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'dia': { title: 'DIA', icon: 'chart-no-axes-combined', description: '다우 ETF 실시간 시세', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'night-futures': { title: '코스피200 야간선물', icon: 'moon-star', description: '야간 선물 흐름', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'news-caption': { title: '헤드라인', icon: 'radio-tower', description: '오늘의 주요뉴스 제목이 아래에서 위로 한 줄씩 (방송 자막)', defaultPlacement: 'center', defaultCenterView: 'news' },
    'news-feed': { title: '뉴스', icon: 'newspaper', description: '검색·분류별 뉴스 피드', defaultPlacement: 'center', defaultCenterView: 'news' },
    'schedule': { title: '주요일정', icon: 'calendar-days', description: '경제지표·실적 발표 일정 (발표·예측·이전)', defaultPlacement: 'right' },
    'industry': { title: '업종', icon: 'layout-grid', description: '업종 ETF 등락률 및 시가총액 상위 종목', defaultPlacement: 'left', defaultLeftTab: 'industry' },
    'dollar-index': { title: 'DXY 달러인덱스', icon: 'chart-no-axes-combined', description: '미국 달러인덱스 실시간 시세', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
    'wti': { title: 'WTI 유가', icon: 'chart-no-axes-combined', description: 'WTI 원유 실시간 시세', defaultPlacement: 'left', defaultLeftTab: 'realtime' },
  });
}());
