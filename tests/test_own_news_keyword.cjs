// 투자의견 / 실적 own news: one hashtag, and that tag joins the industry-map / 거래대금 keyword rotation.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

async function load(ownRows, aiItems = [], now = Date.now()) {
  const dom = new JSDOM('<!doctype html><body></body>', { runScripts: 'outside-only' });
  const w = dom.window;
  w.Date.now = () => now;
  w.fetch = async url => ({ ok: true, json: async () => (String(url).includes('/news/macro/us')
    ? { ok: true, items: ownRows } : { ok: true, items: String(url).includes('/market') ? [] : aiItems }) });
  w.eval(read('frontend/widgets/news/us-macro-news.js'));
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  await w.GaemiGTPUsMacroNews.load();
  await w.GaemiGTPUsNewsAi.load();
  return w;
}

test('one tag: a change beats a hold', async () => {
  const w = await load([]);
  const tag = w.GaemiGTPUsNewsAi.ownTag;
  assert.equal(tag('투자의견', ['목표주가상향', '투자의견유지']), '목표주가상향');
  assert.equal(tag('투자의견', ['목표주가유지', '투자의견상향']), '투자의견상향');
  assert.equal(tag('투자의견', ['#목표주가하향', '#투자의견유지']), '목표주가하향');
  assert.equal(tag('실적', ['실적', '실적예상치상회', 'EPS예상치상회']), 'EPS예상치상회');
  assert.equal(tag('실적', ['실적', 'EPS예상치하회', '매출예상치상회']), 'EPS예상치하회');
  assert.equal(tag('실적', ['매출 예상치 2.1% 상회']), '매출 예상치 2.1% 상회');
  assert.equal(tag('실적', ['실적예상치상회', 'EPS 예상치 7.3% 상회']), 'EPS 예상치 7.3% 상회');
  w.close();
});

test('24-hour boundary uses source publication time and keeps 13-hour-old issues', async () => {
  const now = Date.parse('2026-12-07T00:10:00Z');
  const stamp = hours => new Date(now - hours * 3600e3).toISOString();
  const own = (tag, hours) => ({ source: '개미지티피', category: '투자의견', tickers: ['CRM'],
    issues: [tag], published_at: stamp(hours) });
  const w = await load([own('목표주가상향', 13), own('목표주가하향', 24)], [], now);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('CRM')], ['목표주가 상향']);
  w.close();
});

test('rolling labels show elapsed minutes or whole hours without extra prefixes', async () => {
  const now = Date.parse('2026-12-07T00:10:00Z'); // 09:10 KST
  const w = await load([], [], now);
  const el = w.document.createElement('div');
  w.document.body.append(el);
  const render = entry => w.GaemiGTPUsNewsAi.renderRotating(el, () => [entry]);
  render({ tag: '목표주가 상향', at: '2026-12-07T00:00:00Z' });
  assert.equal(el.textContent, '목표주가 상향 10분 전');
  assert.equal(el.querySelector('.ai-stock-keyword-text').textContent, '목표주가 상향');
  assert.equal(el.querySelector('.ai-stock-keyword-age').textContent, '10분 전');
  render({ tag: '공급 계약', at: '2026-12-06T14:59:00Z' });
  assert.equal(el.textContent, '공급 계약 9시간 전');
  render({ tag: 'AI 수요', at: '2026-12-07T00:01:00Z', timeKind: 'analysis' });
  assert.equal(el.textContent, 'AI 수요 9분 전');
  render({ tag: '새 소식', at: new Date(now - 59000).toISOString() });
  assert.equal(el.textContent, '새 소식 방금');
  for (const [minutes, label] of [[1, '1분 전'], [12, '12분 전'], [59, '59분 전'],
    [60, '1시간 전'], [180, '3시간 전'], [1080, '18시간 전'], [1439, '23시간 전']]) {
    render({ tag: '이슈', at: new Date(now - minutes * 60000).toISOString() });
    assert.equal(el.textContent, '이슈 ' + label);
  }
  render({ tag: '만료', at: '2026-12-06T00:10:00Z' });
  assert.equal(el.textContent, '');
  render({ tag: '미래', at: '2026-12-07T01:00:00Z' });
  assert.equal(el.textContent, '');
  w.close();
});

test('elapsed labels advance in place and expire from cached data at 24 hours', async () => {
  const now = Date.parse('2026-12-07T00:10:00Z');
  const w = await load([], [], now);
  let tick;
  w.setInterval = fn => { tick = fn; };
  // Re-register the loader with a controllable rotation tick.
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  const el = w.document.createElement('div');
  w.document.body.append(el);
  w.GaemiGTPUsNewsAi.renderRotating(el, () => [{ tag: '계약 체결', at: new Date(now - 59000).toISOString() }]);
  assert.equal(el.textContent, '계약 체결 방금');
  w.Date.now = () => now + 1000;
  tick();
  assert.equal(el.textContent, '계약 체결 1분 전');
  w.Date.now = () => now + 24 * 3600e3;
  tick();
  assert.equal(el.textContent, '');
  w.close();
});

test('own tags of the last 24 hours rotate with the AI keywords', async () => {
  const now = Date.now();
  const w = await load([
    { id: 'a', source: '개미지티피', category: '투자의견', tickers: ['CRM'],
      issues: ['목표주가하향', '투자의견유지'], published_at: new Date(now - 3600e3).toISOString() },
    { id: 'b', source: '개미지티피', category: '투자의견', tickers: ['CRM'],
      issues: ['목표주가상향'], published_at: new Date(now - 30 * 3600e3).toISOString() },
    { id: 'c', source: '개미지티피', category: '실적', tickers: ['SNOW'],
      issues: ['EPS 예상치 7.3% 상회'], published_at: new Date(now - 7200e3).toISOString() },
    { id: 'd', source: '연합뉴스', category: '투자의견', tickers: ['CRM'],
      issues: ['투자의견상향'], published_at: new Date(now - 60e3).toISOString() }
  ]);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('CRM', now)], ['목표주가 하향']);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('$SNOW', now)], ['EPS 예상치 7.3% 상회']);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('NVDA', now)], []);
  w.close();
});

test('all own stock categories use their actual keyword, excluding own 속보 rows and absent keywords', async () => {
  const now = Date.parse('2026-12-07T14:00:00Z');
  const categories = ['계약','제품','재무','인수합병','법률','수급','움직임','일정','정책·규제'];
  const rows = categories.map((category,i) => ({
    source:'개미지티피', category, tickers:['AMZN'],
    keyword:'사실형 키워드 '+i, issues:['다른 표시'],
    published_at:new Date(now-(i+1)*60000).toISOString()
  }));
  const row = (keyword, source, category, tickers, minutes) => ({
    keyword, source, category, tickers, published_at:new Date(now-minutes*60000).toISOString()
  });
  rows.push(
    row('외신 키워드','FinancialJuice','속보',['AMZN'],1.5),
    row('','FinancialJuice','속보',['AMZN'],1),
    row('속보 분류','개미지티피','속보',['AMZN'],1),
    row('다른 종목','개미지티피','제품',['TSLA'],1),
    row('24시간 만료','개미지티피','제품',['AMZN'],1440),
    row('미래 기사','개미지티피','제품',['AMZN'],-1),
    row('','개미지티피','제품',['AMZN'],1),
    row('사실형 키워드 0','개미지티피','제품',['AMZN'],30)
  );
  const w=await load(rows,[],now);
  const expected=categories.map((_,i)=>'사실형 키워드 '+i);
  expected.splice(1,0,'외신 키워드');
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('AMZN',now)],expected);
  const el=w.document.createElement('div');
  w.document.body.append(el);
  w.GaemiGTPUsNewsAi.renderKeyword(el,'TSLA');
  assert.equal(el.querySelector('.ai-stock-keyword-text').textContent,'다른 종목');
  assert.equal(el.querySelector('.ai-stock-keyword-age').textContent,'1분 전');
  w.close();
});

test('only broadcast trading-value keywords show elapsed time on the right; their keyword line wraps left-aligned under the name (두 줄, 민재 2026-12-19)', async () => {
  const now = Date.parse('2026-12-07T14:00:00Z');
  const w = await load([{ source:'개미지티피', category:'인수합병', tickers:['TSLA'],
    keyword:'합병 협상 종료', published_at:new Date(now-3600000).toISOString() }], [], now);
  const style = w.document.createElement('style');
  style.textContent = read('frontend/shell/left-market-sidebar/market-sidebar.css') + '\n' +
    read('frontend/widgets/trading-value/trading-value.css');
  w.document.head.append(style);
  w.document.body.innerHTML = '<div class="gtv"><div id="marketRankingList"><span class="market-stock-issue" id="value"></span></div><div id="krPopularRows"><span class="market-stock-issue" id="popular"></span></div></div><div class="industry-map-stock-issue" id="industry"></div>';
  const value = w.document.getElementById('value'), industry = w.document.getElementById('industry'), popular = w.document.getElementById('popular');
  for (const el of [value,industry,popular]) w.GaemiGTPUsNewsAi.renderKeyword(el,'TSLA');
  const css = (el, selector) => w.getComputedStyle(el.querySelector(selector));
  assert.equal(css(value,'.ai-stock-keyword-age').display,'none', 'news page has no elapsed time');
  assert.equal(css(value,'.ai-stock-keyword-line').gap,'0');
  assert.equal(css(value,'.ai-stock-keyword-line').alignItems,'center');
  w.document.documentElement.setAttribute('data-broadcast-market-layout', '');
  assert.equal(css(value,'.ai-stock-keyword-age').display,'inline-block');
  assert.equal(value.querySelector('.ai-stock-keyword-age').textContent,'1시간 전');
  assert.equal(css(popular,'.ai-stock-keyword-age').display,'none', 'popularity remains unchanged');
  assert.equal(css(value,'.ai-stock-keyword-text').textAlign,'left');
  assert.equal(css(value,'.ai-stock-keyword-text').whiteSpace,'normal');
  assert.equal(css(value,'.ai-stock-keyword-line').gap,'8px');
  assert.equal(css(value,'.ai-stock-keyword-line').alignItems,'last baseline');
  assert.equal(css(popular,'.ai-stock-keyword-line').alignItems,'center');
  assert.notEqual(css(industry,'.ai-stock-keyword-age').display,'none');
  assert.equal(css(industry,'.ai-stock-keyword-text').textAlign,'left');
  assert.equal(industry.textContent,'합병 협상 종료 1시간 전');
  w.close();
});

test('외신 wire news joins the keyword rotation of the company its server rules named', async () => {
  const now = Date.parse('2026-12-14T06:40:00Z');
  const w = await load([
    { id:'w1', source:'FinancialJuice', category:'속보', tickers:['NVDA'],
      keyword:'엔비디아 중국 파트너 H3C, 칩 구매 재정 지원 축소',
      title:'엔비디아의 중국 파트너사 H3C가 칩 구매를 위한 재정 지원을 축소했다.',
      published_at:'2026-12-14T06:32:00Z' },
    { id:'w2', source:'FinancialJuice', category:'속보', tickers:[], keyword:'일본 단칸 지수 최고치',
      published_at:'2026-12-14T06:30:00Z' }
  ], [], now);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('NVDA', now)], ['엔비디아 중국 파트너 H3C, 칩 구매 재정 지원 축소']);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('AMD', now)], []);
  w.close();
});

test('only trading value uses the saved premarket article issue rather than the caption keyword', async () => {
  const now = Date.parse('2026-12-20T04:55:00Z');
  const row = {source:'개미지티피', category:'기술적', tickers:['ANT'],
    keyword:'장전 스트롱 바이', issues:['기술적 신호 스트롱 바이'],
    published_at:new Date(now-60000).toISOString()};
  const w=await load([row],[],now);
  const trading=w.document.createElement('div');
  const other=w.document.createElement('div');
  w.GaemiGTPUsNewsAi.renderKeyword(trading,'ANT',{usePremarketIssue:true});
  w.GaemiGTPUsNewsAi.renderKeyword(other,'ANT');
  assert.equal(trading.querySelector('.ai-stock-keyword-text').textContent,'기술적 신호 스트롱 바이');
  assert.equal(other.querySelector('.ai-stock-keyword-text').textContent,'장전 스트롱 바이');
  assert.equal(row.keyword,'장전 스트롱 바이');
  w.close();
});
