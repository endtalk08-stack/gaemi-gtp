const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');

async function verifyHeadlineWidget(run, equal) {
  const now = new Date().toISOString();
  const rows = [
    {source:'개미지티피', category:'종목', article_format:'kr_popular_published_summary',
      tickers:['0015S0'], stock_name:'페스카로', keyword:'자동차·로봇 보안주 부각', published_at:now},
    {source:'개미지티피', category:'종목', article_format:'kr_popular_published_summary',
      tickers:['005930'], stock_name:'삼성전자', keyword:'삼성전자 반도체 강세', published_at:now},
    {source:'개미지티피', category:'종목', stock_name:'무시할 이름', tickers:['NVDA'],
      keyword:'AI 칩 수요', published_at:now}
  ];
  const rendered = [];
  const box = { classList:{add(){}}, querySelectorAll:()=>[], querySelector:()=>null,
    appendChild:span=>rendered.push(span.textContent), clientWidth:600 };
  const document = { readyState:'loading', addEventListener(){}, createElement:()=>({scrollWidth:100}),
    querySelector:selector=>selector.includes('securities-caption') ? box : null };
  const window = {addEventListener(){}, GaemiGTPUsMacroNews:{newsItems:()=>rows},
    GaemiGTPNewsWidget:{relatedStockName:symbol=>symbol === 'NVDA' ? '엔비디아' : ''} };
  run({window,document,fetch:async()=>({ok:true,json:async()=>({items:[]})}),
    requestAnimationFrame(){},setInterval(){},setTimeout(){},clearTimeout(){}});
  await window.GaemiGTPHeadlines.load();
  equal(rendered[0], '페스카로 자동차·로봇 보안주 부각');
  equal(Array.from(window.GaemiGTPHeadlines.securitiesItems(), item=>item.title).join('|'),
    '페스카로 자동차·로봇 보안주 부각|삼성전자 반도체 강세|엔비디아 AI 칩 수요');
}

test('right stock headlines render the published Korean popularity company name', async () => {
  const source = fs.readFileSync(path.join(__dirname, '../frontend/widgets/headlines/headlines.js'), 'utf8');
  await verifyHeadlineWidget(scope => vm.runInNewContext(source, scope), assert.equal);
});
