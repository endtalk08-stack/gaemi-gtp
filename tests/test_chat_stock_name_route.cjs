// A stock name typed in chat must take the same path as a sidebar click.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

const source = fs.readFileSync(
  path.join(__dirname, '..', 'frontend/shell/center-chat/search-controls.js'), 'utf8');
const items = [
  { rank: 1, symbol: 'NVDA', name: '엔비디아', exchange: 'ND', industry: '반도체', price: 150, change_pct: 1.0 },
  { rank: 2, symbol: 'GOOGL', name: '알파벳 A', exchange: 'ND', industry: '미디어', price: 279.06, change_pct: 2.18 },
  { rank: 3, symbol: 'GOOG', name: '알파벳 C', exchange: 'ND', industry: '미디어', price: 270, change_pct: 2.0 },
];

async function typeInChat(query) {
  const dom = new JSDOM('<body><button data-stock-symbol="NVDA" data-current-price="152.8" '
    + 'data-current-change-pct="2.36"></button></body>', { runScripts: 'outside-only' });
  const win = dom.window;
  const calls = [];
  const charts = [];
  win.fetch = async (url) => {
    assert.equal(url, '/market/trading-value?market=us');
    return { ok: true, json: async () => ({ ok: true, items }) };
  };
  win.GaemiGTPApp = { requestStock: (name, selection) => calls.push({ name, selection }) };
  win.GaemiGTPWidgetDock = { setChartSelection: (symbol) => charts.push(symbol) };
  win.eval(source);
  win.GaemiGTPCenterChatSearch.selectStock(query, { enterAnalysis: true });
  await new Promise((resolve) => setTimeout(resolve, 20));
  return { calls, charts };
}

test('typed US names and tickers use the trading-value click selection', async () => {
  for (const [query, symbol, name] of [
    ['엔비디아', 'NVDA', '엔비디아'], ['nvda', 'NVDA', '엔비디아'],
    ['구글', 'GOOGL', '알파벳 A'], ['알파벳 c', 'GOOG', '알파벳 C'],
  ]) {
    const { calls, charts } = await typeInChat(query);
    assert.equal(calls.length, 1, query);
    assert.equal(calls[0].name, name, query);
    assert.equal(calls[0].selection.market, 'us');
    assert.equal(calls[0].selection.menu, 'value');
    assert.equal(calls[0].selection.symbol, symbol);
    assert.equal(calls[0].selection.name, name);
    assert.deepEqual(charts, [symbol]);
  }
});

test('GOOG and GOOGL selections both find the same Alphabet company news', async () => {
  const read = file => fs.readFileSync(path.join(__dirname, '..', 'frontend', file), 'utf8');
  async function search(symbol) {
    const dom = new JSDOM('<body><div id="chatArea"></div></body>',
      { url: 'https://example.test', runScripts: 'outside-only' });
    const w = dom.window;
    w.matchMedia = () => ({ matches: true });
    const item = {
      id: 'alphabet-ai-story', title: '알파벳 AI 광고 소식', body: '알파벳의 AI 광고 사업 소식입니다.',
      display_body: '알파벳의 AI 광고 사업 소식입니다.', published_at: new Date().toISOString(),
      sort_timestamp: Date.now(), main_category: '종목', display_category: '움직임',
      tickers: ['$GOOGL'], industries: ['커뮤니케이션'], issues: ['AI 광고 확대'],
      ai: { symbol: 'GOOGL', name: '알파벳 Class A', industry: '커뮤니케이션' }
    };
    w.GaemiGTPNewsWidget = { relatedStockName: ticker => {
      const value = String(ticker || '').replace(/^\$/, '').replace(/\.(?:O|N|K)$/i, '').toUpperCase();
      return ['GOOG','GOOGL','ALPHABET','GOOGLE'].includes(value) ? '알파벳' : '';
    } };
    w.GaemiGTPNewsData = { getItems: () => [item] };
    w.GaemiGTPFirstReplyActions = { appendFirstReplyActions() {} };
    w.eval(read('js/ticker-marks.js'));
    w.eval(read('js/news-app.js'));
  const realSearchTimeout = w.setTimeout.bind(w);
  w.setTimeout = (fn,ms,...args) => realSearchTimeout(fn,ms===5000?2000:ms,...args);
    w.GaemiGTPApp.requestStock('알파벳', { name: '알파벳', symbol, market: 'us' });
    await new Promise(resolve => setTimeout(resolve, 2100));
    const articles = [...w.document.querySelectorAll('[data-chat-news-article]')];
    assert.equal(articles.length, 1, symbol);
    assert.match(articles[0].textContent, /알파벳의 AI 광고 사업 소식/, symbol);
    dom.window.close();
  }
  await search('GOOG');
  await search('GOOGL');
});

test('the live sidebar row supplies price and change like a click', async () => {
  const { calls } = await typeInChat('엔비디아');
  assert.equal(calls[0].selection.price, 152.8);
  assert.equal(calls[0].selection.change_pct, 2.36);
  assert.equal(calls[0].selection.rank, 1);
});

test('without the sidebar open the TOP20 list supplies price and change', async () => {
  const { calls } = await typeInChat('구글');
  assert.equal(calls[0].selection.price, 279.06);
  assert.equal(calls[0].selection.change_pct, 2.18);
  assert.equal(calls[0].selection.rank, 2);
});

test('names outside the US snapshot keep the previous path', async () => {
  const { calls } = await typeInChat('삼성전자');
  assert.deepEqual(calls, [{ name: '삼성전자', selection: null }]);
});


test('chat stock selection no longer renders an inline chart; shared widget chart and follow-up controls remain', () => {
  const flow = fs.readFileSync(path.join(__dirname, '..', 'frontend/shell/center-chat/analysis-flow.js'), 'utf8');
  const dock = fs.readFileSync(path.join(__dirname, '..', 'frontend/shell/center-chat/widget-dock/widget-dock.js'), 'utf8');
  assert.doesNotMatch(flow, /renderInlineChart|chartHost|us-daily-chart--inline/);
  assert.match(flow, /startTypewriterFlow\(stockName, \[\{/);
  assert.match(dock, /function renderInlineChart\(/);
});

test('production retains the original UI and runs news search without legacy AI or chart requests', () => {
  const read = p => fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom = new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window, d=w.document;
  for (const id of ['mainHeroView','heroStockInput','chatArea','bottomStockInput','stockToolsTrigger','stockCalculatorMenuItem','memoPadMenuItem','sketchPadMenuItem','fortuneMenuItem','centralWidgetDock','leftMarketSidebar','rightPanel']) assert.ok(d.getElementById(id),id);
  assert.equal(d.querySelectorAll('[data-center-mode="news"]').length,2);
  const scripts=[...d.querySelectorAll('script[src]')].map(x=>x.getAttribute('src').split('?')[0]);
  for(const p of ['js/app.js','js/analysis-api.js','js/analysis-status.js','js/why-flow.js','js/materials-flow.js','shell/center-chat/ai-chat.js','shell/center-chat/analysis-flow.js','shell/center-chat/search-controls.js']) assert.ok(!scripts.includes(p),p);
  for(const p of ['js/news-app.js','shell/center-chat/news-search-controls.js','js/first-reply-actions.js','js/reply-speech.js','js/daily-fortune.js','js/fortune-widget.js','widgets/news/news-widget.js','shell/center-chat/widget-dock/widget-dock.js']) assert.ok(scripts.includes(p),p);
  w.fetch=()=>assert.fail('unexpected network request during search');
  w.GaemiGTPWidgetDock={setChartSelection:()=>assert.fail('typed search changed chart')};
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/news-app.js'));
  const queries=[];
  w.addEventListener('gaemi:news-search',e=>queries.push(e.detail.query));
  w.openStockInChat('엔비디아',{name:'엔비디아',symbol:'NVDA',market:'us'});
  assert.deepEqual(queries,['엔비디아']);
  assert.match(d.getElementById('chatArea').textContent,/Thinking/);
  assert.doesNotMatch(d.getElementById('chatArea').textContent,/뭐가 궁금해|미국장 어땠어|왜 빨간불일까/);
  w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/daily-fortune.js'));
  w.eval(read('js/fortune-widget.js'));
  d.getElementById('fortuneMenuItem').click();
  const fortune=d.querySelector('[data-chat-tool-message="fortune"]');
  assert.ok(fortune);
  assert.equal(fortune.querySelectorAll('[data-first-reply-action]').length,5);
  w.GaemiGTPCenterChatSearch.submitChatInput('금리 뉴스');
  assert.deepEqual(queries,['엔비디아','금리 뉴스']);
  assert.equal(fortune.isConnected,true);
  assert.equal(d.querySelector('.us-daily-chart--inline'),null);
  dom.window.close();
});

test('home News shortcut precedes plugins and opens all-news Chat route, not broadcast', () => {
  const read = p => fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom = new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  const button=d.getElementById('heroNewsButton');
  assert.ok(button);
  assert.equal(button.parentElement.querySelector('button'),button);
  assert.deepEqual([...button.parentElement.querySelectorAll('button')].map(b=>b.textContent.trim()),['뉴스','플러그인','관심종목','실시간','프로젝트']);
  w.fetch=()=>assert.fail('shortcut must not fetch AI or quotes');
  w.GaemiCenterNews={showNews:()=>assert.fail('must not open broadcast')};
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/news-app.js'));
  let detail;
  w.addEventListener('gaemi:news-search',e=>{detail=e.detail;});
  w.eval(button.getAttribute('onclick'));
  assert.equal(detail.scope,'all');
  assert.equal(detail.query,'뉴스');
  assert.equal(detail.symbol,null);
  assert.ok(d.getElementById('mainHeroView').classList.contains('hidden'));
  assert.ok(!d.getElementById('mainContent').classList.contains('is-news-view'));
  assert.ok(d.getElementById('bottomStockInput'));
  assert.equal(d.querySelectorAll('[data-center-mode="news"]').length,2);
  dom.window.close();
});

test('all-news preview has no query bubble and retains the five original article actions', () => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document,area=d.getElementById('chatArea');
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/news-app.js'));
  let finish, expectedWait=4000;
  w.setTimeout=(fn,ms)=>{assert.equal(ms,expectedWait);finish=fn;return 1;};
  w.GaemiGTPApp.showAllNews();
  assert.equal(area.querySelector('.gtp-chat-user'),null);
  assert.match(area.textContent,/조회 중입니다/);
  finish();
  assert.match(area.textContent,/뉴스 검색 기능 준비 중/);
  assert.deepEqual([...area.querySelectorAll('[data-first-reply-action]')].map(b=>b.dataset.firstReplyAction),['copy','share','read','like','dislike']);
  area.querySelector('[data-first-reply-action="like"]').click();
  assert.equal(area.querySelector('[data-first-reply-action="like"]').getAttribute('aria-pressed'),'true');
  expectedWait=5000;
  w.GaemiGTPApp.requestStock('엔비디아');
  assert.equal(area.querySelector('.gtp-chat-user').textContent,'엔비디아');
  assert.equal(area.querySelector('.analysis-loading-message.is-shimmer').textContent,'Thinking');
  finish();
  assert.equal(area.querySelector('.analysis-loading-message.is-shimmer'),null);
  assert.match(area.textContent,/뉴스 데이터를 불러올 수 없습니다/);
  assert.equal(area.querySelectorAll('[data-first-reply-action]').length,0);
  assert.ok(d.getElementById('bottomStockInput'));
  dom.window.close();
});


test('home News displays all actual articles with independent original actions and shared updates', async (t) => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document,area=d.getElementById('chatArea');
  t.after(()=>w.close());
  w.fetch=()=>assert.fail('preview must reuse existing data');
  const make=(id,n)=>({id,display_body:'기사 '+id+' 첫 문장입니다.\n\n기사 '+id+' 두 번째 문장입니다.',display_time:'16:0'+n,sort_timestamp:Date.parse('2026-12-13T07:0'+n+':00Z'),published_at:'2026-12-13T07:0'+n+':00Z'});
  const [first,second,third,fourth]=[make('첫째',4),make('둘째',3),make('셋째',2),make('넷째',1)];
  Object.assign(first,{main_category:'종목',display_category:'법률',tickers:['$NVDA','$AAPL','$NVDA'],keyword:'증권 집단소송',issues:['#다른 이슈'],industries:['소프트웨어','소프트웨어'],ai:{alpaca:true},ai_analyzed_at:'2026-12-13T07:04:00Z',published_at:'2026-12-12T08:04:00Z'});
  Object.assign(second,{main_category:'시장',display_category:'지수',markets:['나스닥100'],issues:['#금리 우려','#금리 우려'],ai:{asset:'nasdaq'}});
  Object.assign(third,{main_category:'속보',display_category:'속보',tickers:[],keyword:'정책 발표',published_at:'2026-12-12T14:02:00Z'});
  Object.assign(fourth,{main_category:'종목',display_category:'제품',tickers:['$MU']});
  let rows=[first,second,third,fourth];
  const copied=[],spoken=[],shared=[];
  Object.defineProperty(w.navigator,'clipboard',{value:{writeText:async text=>{copied.push(text);}}});
  Object.defineProperty(w.navigator,'share',{value:async data=>{shared.push(data.text);}});
  w.GaemiGTPReplySpeech={toggle:(text)=>spoken.push(text)};
  w.GaemiGTPNewsWidget={relatedStockName:symbol=>({NVDA:'엔비디아',AAPL:'애플',AVGO:'브로드컴',MU:'마이크론'})[symbol]||''};
  w.eval(read('widgets/news/news-data.js'));
  w.GaemiGTPNewsData.registerReader(()=>rows);
  w.eval(read('js/ticker-marks.js'));
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/news-app.js'));
  w.eval(d.getElementById('heroNewsButton').getAttribute('onclick'));
  const articles=()=>[...area.querySelectorAll('[data-chat-news-article]')];
  const body=node=>node.querySelector('[data-chat-news-body]').textContent;
  const flat=x=>x.display_body.replace(/\s*[\r\n]+\s*/g,' ');
  const action=(node,name)=>node.querySelector('[data-first-reply-action="'+name+'"]');
  assert.equal(area.querySelector('.gtp-chat-user'),null);
  assert.equal(articles().length,4);
  assert.deepEqual(articles().map(body),[first,second,third,fourth].map(flat));
  assert.deepEqual(articles().map(a=>a.querySelector('[data-chat-news-time]').textContent),['16:04','16:03','23:02','16:01']);
  assert.deepEqual(articles().map(a=>a.querySelector('[data-chat-news-date]').textContent),['12/13','12/13','12/12','12/13']);
  assert.equal(articles()[0].querySelector('time').dateTime,'2026-12-13T07:04:00.000Z');
  for(const a of articles()){
    const copy=a.querySelector('.gtp-chat-copy');
    const time=a.querySelector('[data-chat-news-time]');
    const date=a.querySelector('[data-chat-news-date]');
    const bodyNode=copy.querySelector('[data-chat-news-body]');
    const actions=a.querySelector('[data-reply-actions="news-article"]');
    assert.equal(a.querySelector('[data-chat-news-header]'),null);
    assert.equal(time.parentElement,copy);
    assert.equal(copy.firstElementChild,time);
    assert.equal(time.nextElementSibling,bodyNode);
    assert.equal(copy.lastElementChild,bodyNode);
    // Hashtags are internal: no tag row, and the date sits at the right end of the icon row.
    assert.equal(a.querySelector('[data-chat-news-tags],[data-news-tag]'),null);
    assert.equal(a.textContent.includes('#'),false);
    assert.equal(date.parentElement,actions);
    assert.equal(actions.lastElementChild,date);
    assert.equal(time.style.float,'');
    assert.equal(date.style.float,'');
    assert.equal(date.style.marginInlineStart,'auto');
    assert.equal(date.style.flex,'0 0 auto');
    assert.equal(date.className,time.className);
    assert.equal(date.dateTime,time.dateTime);
    assert.equal(copy.style.display,'flow-root');
    assert.equal(copy.style.textAlign,'justify');
    assert.equal(copy.style.textAlignLast,'start');
    assert.equal(bodyNode.textContent.includes('\n'),false);
    assert.equal(copy.style.fontSize,'');
    assert.ok(!copy.className.includes('flex'));
    assert.equal(copy.nextElementSibling,actions);
    assert.equal(a.lastElementChild,actions);
    assert.equal(actions.querySelector('[data-main-category-mark],[data-category-mark]'),null);
    assert.ok(!time.classList.contains('text-xs'));
    for (const key of ['fontSize','fontFamily','fontWeight','lineHeight']) assert.equal(time.style[key],'inherit');
    assert.equal(date.style.fontSize,'var(--gtp-type-body)');
    assert.equal(date.style.fontWeight,'var(--gtp-weight-body)');
    assert.equal(date.style.lineHeight,'1.65');
    assert.deepEqual([...a.querySelectorAll('[data-first-reply-action]')].map(b=>b.dataset.firstReplyAction),['copy','share','read','like','dislike']);
  }
  assert.match(read('theme/theme.css'),/--gtp-type-body: 16px/);
  assert.match(read('theme/theme.css'),/@media \(max-width: 640px\)\s*\{\s*:root\s*\{[^}]*--gtp-type-body: 14px/);
  assert.match(read('css/app.css'),/\.gtp-chat-copy\s*\{[^}]*font-size: var\(--gtp-type-body\)/);
  const labels=(a,selector)=>[...a.querySelectorAll(selector)].map(el=>el.textContent);
  assert.deepEqual(articles().map(a=>labels(a,'[data-ticker-mark]')),[[],[],[],[]]);
  assert.equal(articles()[0].querySelector('time').className,'inline-block whitespace-nowrap text-[#64748b] dark:text-[#a1a1aa]');
  const secondNode=articles()[1];
  action(secondNode,'copy').click();
  action(secondNode,'share').click();
  action(secondNode,'read').click();
  action(secondNode,'like').click();
  await Promise.resolve();
  assert.deepEqual(copied,[second.display_body]);
  assert.deepEqual(shared,[second.display_body]);
  assert.deepEqual(spoken,[second.display_body]);
  assert.equal(action(secondNode,'like').getAttribute('aria-pressed'),'true');
  assert.equal(action(articles()[0],'like').getAttribute('aria-pressed'),'false');
  const newItem=make('신규',5);
  rows=[newItem,...rows];
  w.GaemiGTPNewsData.notify();
  assert.deepEqual(articles().map(body),[newItem,first,second,third,fourth].map(flat));
  const newItemActions=articles()[0].querySelector('[data-reply-actions="news-article"]');
  assert.ok(newItemActions);
  assert.equal(articles()[0].querySelector('[data-chat-news-tags],[data-news-tag]'),null);
  assert.equal(newItemActions.lastElementChild.dataset.chatNewsDate,'true');
  assert.equal(articles()[2],secondNode,'unchanged article and actions must survive refresh');
  assert.equal(action(secondNode,'like').getAttribute('aria-pressed'),'true');
  rows=[];w.GaemiGTPNewsData.notify();
  assert.equal(articles().length,0);
  assert.match(area.textContent,/표시할 뉴스가 없습니다/);
  rows=[first,second,third,fourth];w.GaemiGTPNewsData.notify();
  assert.equal(articles().length,4,'restoring data must not duplicate old articles');
  w.GaemiGTPApp.requestStock('엔비디아');
  w.GaemiGTPNewsData.notify();
  assert.equal(articles().length,0);
  assert.equal(area.querySelector('.gtp-chat-user').textContent,'엔비디아');
  assert.match(area.textContent,/Thinking/);
  assert.equal(d.querySelectorAll('[data-center-mode="news"]').length,2);
});


test('colored ticker marks use fixed company colors and stable fallback without assigning arbitrary related symbols', () => {
  const dom=new JSDOM('',{runScripts:'outside-only'});
  const w=dom.window;
  w.eval(fs.readFileSync(path.join(__dirname,'..','frontend/js/ticker-marks.js'),'utf8'));
  const marks=w.GaemiGTPTickerMarks;
  assert.equal(marks.stock('$TSLA').color,'#d8212c');
  assert.equal(marks.stock('MU').color,'#284a91');
  assert.equal(marks.stock('UNKNOWN').color,marks.stock('$unknown').color);
  assert.equal(marks.stock('BRK.B').label,'BRK.B');
  assert.equal(marks.stock('invalid symbol'),null);
  assert.equal(marks.market('S&P500').label,'SPX');
  assert.equal(marks.market('BTC').label,'BTC');
  assert.equal(marks.market('국제유가').label,'WTI');
  assert.equal(marks.forNews({main_category:'업종',ai:{asset:'sox'}}).label,'SOX');
  assert.equal(marks.forNews({main_category:'시장',markets:['미 국채','달러']}).label,'시장');
  assert.equal(marks.forNews({main_category:'종목',tickers:['NVDA','TSLA']}).label,'종목');
  assert.equal(marks.forNews({main_category:'속보',tickers:['NVDA']}).label,'외신');
  assert.equal(marks.forMainCategory({main_category:'속보'}).label,'외신');
  assert.equal(marks.forCategory({display_category:'속보'}).label,'외신');
  assert.equal(marks.forCategory({display_category:'외신'}).color,'#b23b42');
  assert.deepEqual(Array.from(marks.forNewsList({main_category:'속보',tickers:[]}),m=>m.label),[]);
  assert.equal(marks.forNews({main_category:'시장',article_format:'bitcoin_two_sentence_summary'}).label,'BTC');
  assert.equal(marks.create(marks.stock('LONGTICKER')).textContent,'LONGTICKER');
  for (const mark of [marks.stock('NVDA'),marks.stock('LONGTICKER'),marks.market('BTC'),marks.market('NDX'),marks.market('DXY'),marks.market('GOLD')]) {
    const el=marks.create(mark);
    assert.equal(el.style.width,'46px');
    assert.equal(el.style.minWidth,'46px');
    assert.equal(el.style.maxWidth,'46px');
    assert.equal(el.style.height,'23px');
    assert.equal(el.style.borderRadius,'4px');
  }
  assert.equal(marks.forCategory({main_category:'종목',display_category:'법률'}).color,'#704b96');
  assert.equal(marks.forCategory({main_category:'종목',display_category:'제품'}).color,'#315c94');
  assert.equal(marks.create(marks.forCategory({display_category:'제품'}),'category').dataset.categoryMark,'제품');
  assert.equal(marks.market('GOLD').label,'XAU');
  assert.equal(marks.market('DXY').label,'DXY');
  assert.equal(marks.create(marks.stock('NVDA')).querySelector('img,svg'),null);
  dom.window.close();
});

test('main and bottom search reuse the same news data, with ordered animated articles and no unrelated symbols', () => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document,area=d.getElementById('chatArea');
  w.fetch=()=>assert.fail('search must not fetch any endpoints');
  w.GaemiGTPWidgetDock={setChartSelection:()=>assert.fail('search must not change charts')};
  const pending=new Map();let timer=0;
  w.setTimeout=(fn,ms)=>{const id=++timer;pending.set(id,{fn,ms});return id;};
  w.clearTimeout=id=>pending.delete(id);
  const advance=()=>{const entry=pending.entries().next().value;assert.ok(entry);const [id,task]=entry;pending.delete(id);task.fn();return task.ms;};
  const drain=()=>{let count=0;while(pending.size){assert.ok(count++<1000);advance();}};
  const make=(id,symbol,body,ts,extra={})=>({id,display_body:body,tickers:['$'+symbol],main_category:'종목',display_category:'제품',sort_timestamp:ts,...extra});
  const now1=make('now1','NOW','서비스나우 첫 뉴스의 본문입니다. 두 문장을 그대로 표시합니다.',100,{keyword:'제품 발표',industries:['소프트웨어']});
  const now2=make('now2','NOW','다른 서비스나우 뉴스의 실제 본문입니다. 두 번째 문장입니다.',300,{industries:['소프트웨어']});
  const nvda=make('nvda','NVDA','엔비디아 뉴스입니다. Now is a common English word.',200,{industries:['반도체']});
  w.GaemiGTPNewsWidget={relatedStockName:symbol=>({NOW:'서비스나우',NVDA:'엔비디아'})[String(symbol).toUpperCase()]||''};
  w.eval(read('widgets/news/news-data.js'));
  let searchRows=[now1,nvda,now2];
  w.GaemiGTPNewsData.registerReader(()=>searchRows);
  w.eval(read('js/ticker-marks.js'));
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/news-app.js'));
  const hero=d.getElementById('heroStockInput'),bottom=d.getElementById('bottomStockInput');
  assert.equal(hero.placeholder,bottom.placeholder);
  w.handleHeroSearch();
  assert.equal(area.querySelector('.gtp-chat-user'),null,'empty search must not default to a stock');
  hero.value='서비스나우';w.handleHeroSearch();
  assert.equal(hero.value,'');
  assert.equal(area.querySelector('.gtp-chat-user').textContent,'서비스나우');
  assert.match(area.textContent,/Thinking/);
  assert.equal(area.querySelectorAll('.analysis-loading-sequence > *').length,1);
  assert.equal(area.querySelector('.analysis-loading-message.is-visible.is-shimmer').textContent,'Thinking');
  assert.equal(area.querySelector('.fm-news-search-dots'),null);
  assert.equal(advance(),5000);
  assert.equal(area.querySelector('.analysis-loading-message.is-shimmer'),null);
  const articles=()=>[...area.querySelectorAll('[data-chat-news-article]')];
  assert.deepEqual(articles().map(a=>a.dataset.chatNewsArticle),['now2','now1']);
  assert.equal(articles()[1].hidden,true);
  assert.ok(articles()[0].querySelector('[data-chat-news-body]').textContent.length<now2.display_body.length);
  drain();
  assert.deepEqual(articles().map(a=>a.querySelector('[data-chat-news-body]').textContent),[now2.display_body,now1.display_body]);
  assert.ok(articles().every(a=>!a.hidden));
  assert.ok(articles().every(a=>a.querySelectorAll('[data-first-reply-action]').length===5));
  const retained=articles()[0];
  const newMatch=make('now3','NOW','새 서비스나우 뉴스입니다.',400,{industries:['소프트웨어']});
  searchRows=[newMatch,now1,nvda,now2];
  w.GaemiGTPNewsData.notify();
  assert.deepEqual(articles().map(a=>a.dataset.chatNewsArticle),['now3','now2','now1']);
  assert.equal(articles()[1],retained);
  assert.equal(pending.size,0,'live updates do not restart the initial animation');
  searchRows=[now1,nvda,now2];w.GaemiGTPNewsData.notify();
  bottom.value='NOW';w.handleBottomSearch();drain();
  assert.equal(bottom.value,'');
  assert.deepEqual(articles().map(a=>a.dataset.chatNewsArticle),['now2','now1']);
  bottom.value='반도체';w.handleBottomSearch();drain();
  assert.deepEqual(articles().map(a=>a.dataset.chatNewsArticle),['nvda']);
  bottom.value='제품 발표';w.handleBottomSearch();advance();
  bottom.value='없는검색어';w.handleBottomSearch();drain();
  assert.equal(articles().length,0);
  assert.match(area.textContent,/관련 뉴스가 없습니다/);
  assert.equal(area.querySelector('.gtp-chat-user').textContent,'없는검색어');
  assert.equal(area.querySelectorAll('[data-first-reply-action]').length,0);
  // Explicit home mascot entry has no user bubble, holds the current snapshot
  // until the same 5-second Thinking transition finishes, then updates live.
  w.GaemiGTPApp.showAllNews({thinking:true});
  assert.equal(area.querySelector('.gtp-chat-user'),null);
  assert.equal(area.querySelector('.analysis-loading-message.is-visible.is-shimmer').textContent,'Thinking');
  assert.equal(articles().length,0);
  w.GaemiGTPNewsData.notify();
  assert.equal(articles().length,0);
  assert.equal(advance(),5000);
  assert.equal(area.querySelector('.analysis-loading-message.is-shimmer'),null);
  assert.deepEqual(articles().map(a=>a.dataset.chatNewsArticle),['now1','nvda','now2'],'all-news keeps the original source order');
  assert.ok(articles().every(a=>!a.hidden));
  assert.equal(pending.size,0);
  dom.window.close();
});


test('Chat articles keep hashtags internal: none drawn and no industry lookup, actions unchanged', async (t) => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document,area=d.getElementById('chatArea');
  t.after(()=>w.close());
  const calls=[];
  w.fetch=async url=>{calls.push(url);return {ok:true,json:async()=>({items:[{symbol:'JNJ.K',industry:'제약'}]})};};
  const row={id:'jnj',display_body:'존슨앤드존슨 임상시험 뉴스',tickers:['$JNJ'],main_category:'종목',keyword:'임상시험 결과',sort_timestamp:Date.now()};
  w.GaemiGTPNewsWidget={relatedStockName:symbol=>symbol==='JNJ'?'존슨앤드존슨':''};
  w.eval(read('widgets/news/news-data.js'));
  w.GaemiGTPNewsData.registerReader(()=>[row]);
  w.eval(read('js/ticker-marks.js'));
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/news-app.js'));
  w.GaemiGTPApp.showAllNews();
  const article=area.querySelector('[data-chat-news-article]');
  const actions=article.querySelector('[data-reply-actions]');
  assert.equal(article.querySelector('[data-chat-news-tags],[data-news-tag],[data-ticker-mark]'),null);
  assert.equal(article.textContent.includes('#'),false);
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(calls,[]);
  assert.equal(article.querySelector('[data-reply-actions]'),actions);
  w.GaemiGTPNewsData.notify();
  assert.equal(area.querySelector('[data-chat-news-article]'),article);
});

test('Chat tab restores home and its News shortcut shares live polling without a news widget', async () => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  const timers=new Map();let next=0, macroLoads=0, aiLoads=0;
  w.setInterval=(fn,ms)=>{timers.set(++next,{fn,ms});return next;};
  w.clearInterval=id=>timers.delete(id);
  w.GaemiGTPUsMacroNews={newsItems:()=>[],load:()=>{macroLoads++;return Promise.resolve([]);}};
  w.GaemiGTPUsNewsAi={newsItems:()=>[],load:()=>{aiLoads++;return Promise.resolve([]);}};
  w.eval(read('widgets/news/news-data.js'));
  w.eval(read('widgets/news/news-widget.js'));
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/news-app.js'));
  w.eval(read('shell/center-chat/news-feed.js'));
  assert.equal(d.querySelector('[data-central-widget-id="news-feed"]'),null);
  w.GaemiCenterNews.showNews();
  w.GaemiCenterNews.showChat();
  assert.equal(d.getElementById('mainHeroView').classList.contains('hidden'),false);
  assert.equal(w.GaemiGTPNewsData.hasSubscribers(),false);
  assert.equal(timers.size,0);
  w.GaemiGTPApp.showAllNews();
  assert.equal(d.getElementById('mainHeroView').classList.contains('hidden'),true);
  assert.equal(d.querySelector('.gtp-chat-user'),null);
  assert.equal(w.GaemiGTPNewsData.hasSubscribers(),true);
  assert.deepEqual([...timers.values()].map(t=>t.ms).sort(),[30000,60000]);
  assert.equal(macroLoads,1);assert.equal(aiLoads,1);
  for(const t of timers.values()) t.fn();
  assert.equal(macroLoads,2);assert.equal(aiLoads,2);
  w.GaemiCenterNews.showChat();
  assert.equal(d.getElementById('mainHeroView').classList.contains('hidden'),false);
  assert.equal(w.GaemiGTPNewsData.hasSubscribers(),false);
  assert.equal(timers.size,0);
  await new Promise(resolve=>setImmediate(resolve));
  dom.window.close();
});

test('home News draws the action icons once for the whole list, not once per article', async (t) => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document,area=d.getElementById('chatArea');
  t.after(()=>w.close());
  w.fetch=()=>assert.fail('preview must reuse existing data');
  const rows=Array.from({length:60},(_,i)=>({id:'n'+i,display_body:'기사 '+i+' 내용입니다.',
    sort_timestamp:Date.parse('2026-12-15T07:00:00Z')-i*60000,published_at:new Date(Date.parse('2026-12-15T07:00:00Z')-i*60000).toISOString(),
    main_category:'속보',display_category:'속보',tickers:[]}));
  w.eval(read('widgets/news/news-data.js'));
  w.GaemiGTPNewsData.registerReader(()=>rows);
  w.eval(read('js/ticker-marks.js'));
  w.eval(read('shell/center-chat/news-search-controls.js'));
  w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/news-app.js'));
  let drawn=0;
  w.lucide={createIcons:()=>{drawn++;}};
  w.eval(d.getElementById('heroNewsButton').getAttribute('onclick'));
  const articles=[...area.querySelectorAll('[data-chat-news-article]')];
  assert.equal(articles.length,60);
  assert.ok(articles.every(a=>a.querySelectorAll('[data-first-reply-action]').length===5),'every article keeps its 5 actions');
  assert.equal(drawn,1,'icons are drawn once after the list, not 60 times');

  // Other callers (a single reply) still get their icons drawn right away.
  drawn=0;
  const anchor=d.createElement('p');
  area.appendChild(anchor);
  w.GaemiGTPFirstReplyActions.appendFirstReplyActions(anchor,'답변','first');
  assert.equal(drawn,1);
});

test('Chat article speaker shows its keyword caption while reading, and only for news articles', () => {
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM('<!doctype html><body><article><div id="a"></div></article><article><div id="b"></div></article><article><div id="s"></div></article></body>',{runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  const captions=[];
  let current=null, playing=false;
  w.GaemiGTPReplySpeech={
    toggle(text,button,options={}){
      if(current&&current.button===button){const old=current;current=null;old.onEnd?.('stopped');return false;}
      if(current){const old=current;current=null;old.onEnd?.('stopped');}
      current={text,button,onEnd:options.onEnd};
      return true;
    },
    finish(){const job=current;current=null;job.onEnd?.('done');}
  };
  w.GaemiGTPNewsWidget={showChatCaption:item=>{captions.push(item.keyword);return true;},hideChatCaption:()=>captions.push('hide')};
  w.GaemiGTPNewsPlay={isPlaying:()=>playing};
  w.eval(read('js/first-reply-actions.js'));
  const add=(id,item)=>w.GaemiGTPFirstReplyActions.appendFirstReplyActions(d.getElementById(id),id+' 본문','news-article','뉴스',item?{icons:false,captionItem:item}:{icons:false});
  const speaker=actions=>actions.querySelector('[data-first-reply-action="read"]');
  const a=speaker(add('a',{keyword:'엔비디아 실적'})), b=speaker(add('b',{keyword:'금리 동결'})), s=speaker(add('s',null));

  a.click();
  assert.deepEqual(captions,['엔비디아 실적']);
  w.GaemiGTPReplySpeech.finish();
  assert.deepEqual(captions,['엔비디아 실적','hide'],'down when the article ends');

  a.click(); a.click();
  assert.deepEqual(captions.slice(2),['엔비디아 실적','hide'],'down when stopped');

  a.click(); b.click();
  assert.deepEqual(captions.slice(4),['엔비디아 실적','hide','금리 동결'],'another article replaces the caption');
  w.GaemiGTPReplySpeech.finish();
  captions.length=0;

  s.click();
  assert.equal(current.text,'s 본문');
  w.GaemiGTPReplySpeech.finish();
  assert.deepEqual(captions,[],'answers without a news row show no caption');

  a.click();
  playing=true; // Chat Play takes over and shows its own caption
  w.GaemiGTPReplySpeech.toggle('play',{},{});
  assert.deepEqual(captions,['엔비디아 실적'],'Play keeps the caption');
  dom.window.close();
});


test('FM NEWS approved article layout uses existing metadata, actions, search and separate interest storage', async t=>{
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document,area=d.getElementById('chatArea');
  t.after(()=>w.close());
  w.GaemiGTPPageMode='news';
  w.matchMedia=()=>({matches:true});
  w.fetch=()=>assert.fail('FM NEWS enhancements must not fetch quotes, AI or new metadata');
  const stock={id:'meta-1',title:'메타, 스마트글래스 판매 중단 판결 항소',keyword:'판매 중단 항소',display_body:'메타가 판결에 항소할 예정이다.\n\n법원은 판매 중단을 명령했다.',main_category:'종목',display_category:'법률',tickers:['$META'],related_sectors:['전자부품·디스플레이'],related_themes:['웨어러블'],company_profiles:{META:'소셜미디어 플랫폼을 운영하는 기업이다.'},ai:{alpaca:true},ai_analyzed_at:'2026-12-25T03:02:52Z',published_at:'2026-12-25T03:01:30Z',sort_timestamp:Date.now()};
  const gold={id:'gold-1',title:'금 가격이 달러 약세에 힘입어 상승했다.',display_body:'금 가격이 달러 약세에 힘입어 상승했다.\n\n달러 약세가 금 수요를 견인했다.',main_category:'시장',display_category:'원자재',markets:['금'],issues:['#달러 약세에 금값 상승'],ai:{market:true,asset:'gold',name:'금'},published_at:'2026-12-25T00:01:00Z',sort_timestamp:Date.now()-1000};
  const wire={id:'wire-1',title:'짧은 속보',display_body:'짧은 속보',keyword:'키워드 속보',source:'FinancialJuice',main_category:'속보',display_category:'속보',published_at:'2026-12-25T00:00:00Z',sort_timestamp:Date.now()-2000};

  const translated={id:'translated-1',source:'백악관',title:'공식 발표 제목',display_body:'공식 발표 번역 내용.',keyword:'정책 발표',main_category:'시장',display_category:'정책',published_at:'2026-12-25T00:00:00Z'};
  const usFeature={id:'us-feature',title:'엔비디아, 수요 증가로 상승',display_body:'엔비디아가 수요 증가에 상승했다.\n\n신규 계약이 확인됐다.',main_category:'종목',display_category:'움직임',article_format:'us_popular_close',stock_name:'엔비디아',tickers:['$NVDA'],company_profiles:{NVDA:'그래픽 처리 장치를 설계하는 기업이다.'},published_at:'2026-12-25T00:00:00Z'};
  const krFeature={id:'kr-feature',title:'삼성전자, 공급 계약에 상승',display_body:'삼성전자가 공급 계약에 상승했다.\n\n신규 계약이 확인됐다.',main_category:'종목',display_category:'움직임',article_format:'kr_popular_published_summary',stock_name:'삼성전자',tickers:['$005930'],company_profiles:{'005930':'전자제품과 반도체를 생산하는 기업이다.'},published_at:'2026-12-25T00:00:00Z'};
  const indicator={id:'indicator',title:'PCE 발표',display_body:'PCE 물가 지수가 발표됐다.',main_category:'시장',display_category:'지표',category:'지표',indicator_intro:'PCE 물가지수는 개인 소비 물가 변화를 측정한다.',published_at:'2026-12-25T00:00:00Z'};
  let favorites=new Set();
  w.GaemiGTPWatchlistWidget={has:s=>favorites.has(s),toggle:s=>favorites.has(s)?favorites.delete(s):favorites.add(s)};
  w.GaemiGTPNewsWidget={relatedStockName:s=>s==='META'?'메타':'',captionOf:item=>item.id==='meta-1'?'메타 판매 중단 항소':item.id==='gold-1'?'금 달러 약세에 상승':item.keyword||''};
  w.eval(read('widgets/news/news-data.js'));w.GaemiGTPNewsData.registerReader(()=>[stock,gold,wire,translated,usFeature,krFeature,indicator]);
  w.eval(read('shell/left-market-sidebar/stock-marks.js'));
  w.eval(read('js/ticker-marks.js'));w.eval(read('js/first-reply-actions.js'));
  w.eval(read('js/news-app.js'));
  const realSearchTimeout = w.setTimeout.bind(w);
  w.setTimeout = (fn,ms,...args) => realSearchTimeout(fn,ms===5000?2000:ms,...args);
  const homeRead=w.GaemiGTPApp.getHomeNewsArticlesForPlay();
  assert.equal(homeRead.length,7);
  assert.ok(homeRead.every(x=>x.article===null));
  assert.equal(homeRead[0].item.id,'meta-1');
  assert.equal(homeRead[0].text,stock.display_body);
  assert.match(homeRead.find(x=>x.item.id==='us-feature').text,/그래픽 처리 장치를 설계하는 기업이다\.$/);
  w.GaemiGTPApp.showAllNews();
  const a=area.querySelector('[data-chat-news-article="meta-1"]');
  assert.equal(a.querySelector('.fm-news-categories').textContent,'종목법률12/25');
  const dateNode=a.querySelector('.fm-news-categories [data-chat-news-date]');
  assert.equal(dateNode.previousElementSibling.textContent,'법률');
  assert.match(dateNode.style.marginInlineStart,/^0(?:px)?$/);
  assert.equal(dateNode.dateTime,'2026-12-25T03:02:52.000Z');
  assert.equal(a.querySelector('.fm-news-title').textContent,stock.title);
  assert.equal(a.querySelector('.fm-news-issue-tags').textContent,w.GaemiGTPNewsWidget.captionOf(stock));
  assert.equal(a.querySelector('[data-chat-news-time]').textContent,'12:02');
  assert.equal(a.querySelector('[data-chat-news-body]').textContent,'메타가 판결에 항소할 예정이다. 법원은 판매 중단을 명령했다.');
  d.getElementById('mainHeroView')?.classList.add('hidden');
  const spoken=w.GaemiGTPApp.getNewsArticlesForPlay().map(x=>[x.article.dataset.chatNewsArticle,x.text]);
  const texts=Object.fromEntries(spoken);
  assert.doesNotMatch(texts['meta-1'],/소셜미디어 플랫폼/);
  assert.match(texts['us-feature'],/그래픽 처리 장치를 설계하는 기업이다\.$/);
  assert.match(texts['kr-feature'],/전자제품과 반도체를 생산하는 기업이다\.$/);
  assert.match(texts.indicator,/PCE 물가지수는 개인 소비 물가 변화를 측정한다\.$/);
  assert.equal(a.querySelector('.fm-news-related-first').textContent,'메타META');
  assert.equal(a.querySelector('.fm-news-tags').textContent,'전자부품·디스플레이웨어러블메타 판매 중단 항소');
  assert.equal(a.querySelector('.fm-news-sector-tags').textContent,'전자부품·디스플레이');
  assert.equal(a.querySelector('.fm-news-theme-tags').textContent,'웨어러블');
  assert.equal(a.querySelector('.fm-news-tags').parentElement,a.querySelector('.fm-news-related'));
  assert.deepEqual([...a.querySelectorAll('.fm-news-tag-group')].map(x=>x.textContent),['전자부품·디스플레이','웨어러블','메타 판매 중단 항소']);
  assert.equal(a.querySelector('.fm-news-related-target').nextElementSibling,a.querySelector('.fm-news-tags'));
  assert.ok(a.querySelector('.fm-news-local-logo svg'));
  const actions=a.querySelector('[data-reply-actions]');
  assert.equal(actions.querySelectorAll('[data-first-reply-action]').length,5);
  assert.equal(actions.querySelector('[data-chat-news-date]'),null);
  assert.equal(a.querySelectorAll('[data-chat-news-date]').length,1);
  assert.equal(a.querySelector('.fm-news-related').nextElementSibling,actions);
  a.querySelector('[data-chat-news-stock-watch]').click();
  assert.equal(a.querySelector('[data-chat-news-stock-watch]').getAttribute('aria-pressed'),'true');
  const m=area.querySelector('[data-chat-news-article="gold-1"]');
  const b=m.querySelector('[data-chat-news-market-watch]');
  b.click();
  assert.equal(b.getAttribute('aria-pressed'),'true');
  assert.deepEqual(JSON.parse(w.localStorage.getItem('gaemiGTP_market_watchlist_v1')),[{symbol:'XAU',name:'금'}]);
  assert.equal(favorites.has('XAU'),false);
  const wireCard=area.querySelector('[data-chat-news-article="wire-1"]');
  assert.equal(wireCard.querySelector('[data-chat-news-body]').textContent,'짧은 속보');
  assert.equal(wireCard.querySelector('.fm-news-categories').textContent,'외신12/25');
  assert.equal(wireCard.querySelector('.fm-news-categories [data-chat-news-date]').previousElementSibling.textContent,'외신');
  assert.equal(wireCard.querySelector('[data-reply-actions] [data-chat-news-date]'),null);
  assert.equal(wireCard.querySelector('.fm-news-title'),null);
  assert.equal(wireCard.querySelector('.fm-news-issue-tags'),null);
  assert.doesNotMatch(wireCard.textContent,/키워드 속보/);
  const translatedCard=area.querySelector('[data-chat-news-article="translated-1"]');
  assert.equal(translatedCard.querySelector('.fm-news-title'),null);
  assert.equal(translatedCard.querySelector('[data-chat-news-body]').textContent,'공식 발표 번역 내용.');
  assert.equal(m.querySelector('.fm-news-title').textContent,w.GaemiGTPNewsWidget.captionOf(gold));
  assert.equal(m.querySelector('.fm-news-issue-tags').textContent,w.GaemiGTPNewsWidget.captionOf(gold));
  m.querySelector('.fm-news-target-name').click();
  await new Promise(resolve=>setTimeout(resolve,2100));
  assert.deepEqual([...area.querySelectorAll('[data-chat-news-article]')].map(x=>x.dataset.chatNewsArticle),['gold-1']);
  w.GaemiGTPApp.showAllNews();
  area.querySelector('[data-chat-news-article="meta-1"] .fm-news-target-name').click();
  await new Promise(resolve=>setTimeout(resolve,2100));
  assert.deepEqual([...area.querySelectorAll('[data-chat-news-article]')].map(x=>x.dataset.chatNewsArticle),['meta-1']);
  const css=read('shell/center-chat/news-feed.css');
  assert.match(css,/\.fm-news-article-feed \{ width:100%; max-width:680px/);
  assert.match(css,/\.fm-news-categories \{[^}]*flex-wrap:wrap/);
  assert.match(css,/\.fm-news-related \{[^}]*border:0; background:transparent/);
  assert.match(css,/\.fm-news-tags \{[^}]*justify-content:flex-start/);
  assert.match(css,/\.fm-news-tag-group \{ display:contents; \}/);
  assert.match(css,/\.fm-news-tag-group \.fm-news-link \{[^}]*border:0; border-radius:6px/);
});

test('FM NEWS uses default browser Korean voice without a voice picker or stored choice',async t=>{
  const dom=new JSDOM('<body><header><button data-chat-play>Play</button></header></body>',{url:'https://example.test/',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  t.after(()=>w.close());
  w.GaemiGTPPageMode='news';
  w.fetch=()=>assert.fail('Speech must not issue a network fetch');
  w.localStorage.setItem('gaemiGTP_news_reader_voice_v1','ko-old');
  const spoken=[];
  const synth=new w.EventTarget();
  Object.assign(synth,{getVoices:()=>[{voiceURI:'ko-old',lang:'ko-KR'}],speak:u=>spoken.push(u),cancel(){},speaking:true,paused:false});
  w.speechSynthesis=synth;
  w.SpeechSynthesisUtterance=function(text){this.text=text;};
  w.eval(fs.readFileSync(path.join(__dirname,'..','frontend/js/reply-speech.js'),'utf8'));
  if(d.readyState==='loading')await new Promise(resolve=>d.addEventListener('DOMContentLoaded',resolve,{once:true}));
  assert.equal(d.querySelector('[data-news-voice-picker]'),null);
  w.GaemiGTPReplySpeech.speak('새로운 시장 뉴스입니다.');
  assert.equal(spoken.at(-1).lang,'ko-KR');
  assert.equal(spoken.at(-1).voice,undefined);
  assert.equal(spoken.at(-1).text,'새로운 시장 뉴스입니다.');
  w.GaemiGTPPageMode='broadcast';
  w.GaemiGTPReplySpeech.speak('방송 쪽 기본 동작 유지');
  assert.equal(spoken.at(-1).voice,undefined);
  assert.equal(spoken.at(-1).lang,'ko-KR');
  w.GaemiGTPReplySpeech.stop();
});

test('FM NEWS continuous listening introduces a changed category only, without changing the body or order',async t=>{
  const dom=new JSDOM('<body><button data-chat-play></button></body>',{url:'https://example.test/',runScripts:'outside-only'});
  const w=dom.window,d=w.document;t.after(()=>w.close());
  w.GaemiGTPPageMode='news';
  w.speechSynthesis={speak(){}};
  w.SpeechSynthesisUtterance=function(text){this.text=text;};
  const entries=['속보','속보','종목','시장','업종','테마',''].map((category,i)=>{
    const article=d.createElement('article');d.body.append(article);
    return {article,text:'본문 '+i,item:{main_category:category}};
  });
  const timers=[];const spoken=[];let callback;
  w.setTimeout=fn=>{timers.push(fn);return timers.length;};
  w.clearTimeout=()=>{};
  w.GaemiGTPReplySpeech={speak(text,opts){spoken.push(text);callback=opts.onEnd;return true;},stop(){}};
  w.GaemiGTPApp={getNewsArticlesForPlay:()=>entries};
  w.eval(fs.readFileSync(path.join(__dirname,'..','frontend/js/news-play.js'),'utf8'));
  w.GaemiGTPNewsPlay.toggle();
  for(let i=0;i<entries.length;i++){callback('done');timers.shift()?.();}
  assert.deepEqual(spoken,['외신입니다. 본문 0','본문 1','종목 뉴스입니다. 본문 2','시장 뉴스입니다. 본문 3','섹터 뉴스입니다. 본문 4','업종 뉴스입니다. 본문 5','본문 6']);
  assert.deepEqual(entries.map(e=>e.text),entries.map((_,i)=>'본문 '+i));
  w.GaemiGTPPageMode='broadcast';
  w.GaemiGTPNewsPlay.toggle();
  assert.equal(spoken.at(-1),'본문 0');
  w.GaemiGTPNewsPlay.stop();
});

test('Reuters domestic company article reuses verified names and subject keyword without duplicating codes', t=>{
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  t.after(()=>w.close());
  w.GaemiGTPPageMode='news';
  w.matchMedia=()=>({matches:true});
  w.fetch=()=>assert.fail('no new requests for article display');
  w.GaemiGTPWatchlistWidget={has:()=>false,toggle:()=>{}};
  w.eval(read('widgets/news/news-widget.js'));
  assert.equal(w.GaemiGTPNewsWidget.relatedStockName('$000660'),'SK하이닉스');
  assert.equal(w.GaemiGTPNewsWidget.relatedStockName('005930'),'삼성전자');
  const base={source:'개미지티피',provider:'Reuters',ai:{alpaca:true,reuters:true},main_category:'종목',display_category:'수급',category:'수급',keyword:'HBM4E 양산',issues:['HBM4E 양산'],published_at:new Date().toISOString(),sort_timestamp:Date.now(),display_body:'SK하이닉스가 HBM4E 양산을 시작했다.'};
  const article={...base,id:'kr-reuters',title:'SK하이닉스, HBM4E 칩 양산 개시',tickers:['$000660','$005930','$NVDA']};
  assert.equal(w.GaemiGTPNewsWidget.captionOf(article),'SK하이닉스 HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,keyword:'SK하이닉스 HBM4E 양산'}),'SK하이닉스 HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,main_category:'시장'}),'HBM4E 양산');
  const unknown={...base,id:'unknown',title:'종목 소식',tickers:['$999999']};
  w.eval(read('widgets/news/news-data.js'));w.GaemiGTPNewsData.registerReader(()=>[article,unknown]);
  w.eval(read('shell/left-market-sidebar/stock-marks.js'));
  w.eval(read('js/ticker-marks.js'));w.eval(read('js/first-reply-actions.js'));w.eval(read('js/news-app.js'));
  w.GaemiGTPApp.showAllNews();
  const card=d.querySelector('[data-chat-news-article="kr-reuters"]');
  assert.equal(card.querySelector('.fm-news-title').textContent,article.title);
  assert.equal(card.querySelector('.fm-news-issue-tags').textContent,'SK하이닉스 HBM4E 양산');
  assert.deepEqual([...card.querySelectorAll('.fm-news-target-name')].map(e=>e.textContent),['SK하이닉스','삼성전자','엔비디아']);
  assert.deepEqual([...card.querySelectorAll('.fm-news-target-ticker')].map(e=>e.textContent),['000660','005930','NVDA']);
  assert.equal(d.querySelector('[data-chat-news-article="unknown"] .fm-news-target-name').textContent,'999999');
  assert.equal(d.querySelector('[data-chat-news-article="unknown"] .fm-news-target-ticker'),null);
});

test('news stock logo uses bundled viewBox, keeping default for 24x24 marks',t=>{
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;t.after(()=>w.close());
  w.GaemiGTPPageMode='news';w.matchMedia=()=>({matches:true});
  w.fetch=()=>assert.fail('No external logo request');
  w.GaemiGTPNewsWidget={relatedStockName:s=>({MSFT:'마이크로소프트',AMZN:'아마존',NVDA:'엔비디아'})[s]||''};
  w.eval(read('widgets/news/news-data.js'));
  const rows=['MSFT','AMZN','NVDA'].map(symbol=>({id:symbol,title:symbol+' 제목',keyword:'신규 소식',display_body:'기업 뉴스 본문이다.',main_category:'종목',display_category:'제품',tickers:['$'+symbol],published_at:new Date().toISOString()}));
  w.GaemiGTPNewsData.registerReader(()=>rows);
  w.eval(read('shell/left-market-sidebar/stock-marks.js'));
  w.eval(read('js/ticker-marks.js'));w.eval(read('js/first-reply-actions.js'));w.eval(read('js/news-app.js'));
  w.GaemiGTPApp.showAllNews();
  for(const symbol of ['MSFT','AMZN','NVDA']){
    const svg=d.querySelector('[data-chat-news-article="'+symbol+'"] .fm-news-local-logo svg');
    assert.equal(svg.getAttribute('viewBox'),w.GaemiGTPStockMarks[symbol].viewBox||'0 0 24 24');
    assert.equal(svg.querySelector('path').getAttribute('d'),w.GaemiGTPStockMarks[symbol].path);
  }
});

test('analyst headline and issue chip reuse the different stored keyword when identical',async t=>{
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;t.after(()=>w.close());
  w.GaemiGTPPageMode='news';w.matchMedia=()=>({matches:true});w.setInterval=()=>0;
  w.fetch=()=>assert.fail('No new data or AI request for analyst chip');
  w.eval(read('widgets/news/us-news-ai.js'));w.eval(read('widgets/news/news-widget.js'));
  const raw='인텔 애널리스트 평균 목표주가가 84.69달러로 내려갔다. 현재 주가보다 48% 높은 수준이다.';
  const article={id:'intel-analyst',source:'개미지티피',title:raw,display_body:raw,keyword:'목표가 하향',issues:['평균 목표주가 84.69달러 하향'],category:'투자의견',main_category:'종목',display_category:'투자의견',tickers:['$INTC'],related_sectors:['반도체'],related_themes:['파운드리'],published_at:new Date().toISOString()};
  w.eval(read('widgets/news/news-data.js'));w.GaemiGTPNewsData.registerReader(()=>[article]);
  w.eval(read('shell/left-market-sidebar/stock-marks.js'));w.eval(read('js/ticker-marks.js'));w.eval(read('js/first-reply-actions.js'));w.eval(read('js/news-app.js'));
  const realSearchTimeout = w.setTimeout.bind(w);
  w.setTimeout = (fn,ms,...args) => realSearchTimeout(fn,ms===5000?2000:ms,...args);
  w.GaemiGTPApp.showAllNews();
  const card=d.querySelector('[data-chat-news-article="intel-analyst"]');
  assert.equal(card.querySelector('.fm-news-title').textContent,'인텔 평균 목표주가 84.69달러 하향');
  assert.equal(card.querySelector('.fm-news-issue-tags').textContent,'인텔 목표가 하향');
  assert.equal(card.querySelector('.fm-news-tags').textContent,'반도체파운드리인텔 목표가 하향');
  assert.equal(w.GaemiGTPNewsWidget.captionOf(article),'인텔 평균 목표주가 84.69달러 하향');
  card.querySelector('.fm-news-issue-tags button').click();
  await new Promise(resolve=>setTimeout(resolve,2100));
  assert.ok(d.querySelector('[data-chat-news-article="intel-analyst"]'));
});

test('sector and theme chips filter actual taxonomy, even when a tag is a listed ticker',async t=>{
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;t.after(()=>w.close());
  w.GaemiGTPPageMode='news';w.matchMedia=()=>({matches:true});
  w.fetch=()=>assert.fail('Taxonomy search must use the existing news snapshot');
  const names={NVDA:'엔비디아','000660':'SK하이닉스',HBM:'허드베이 미네랄스',MSFT:'마이크로소프트'};
  w.GaemiGTPNewsWidget={relatedStockName:s=>names[String(s).replace(/^\$/,'')]||''};
  const base={main_category:'종목',display_category:'제품',published_at:new Date().toISOString(),keyword:'소식'};
  const rows=[
    {...base,id:'memory',title:'메모리 양산',display_body:'메모리 제품을 양산한다.',tickers:['$000660'],related_sectors:['반도체'],related_themes:['HBM'],sort_timestamp:4},
    {...base,id:'gpu',title:'GPU 제품',display_body:'GPU를 출시했다.',tickers:['$NVDA'],related_sectors:['반도체'],related_themes:['AI 가속기'],sort_timestamp:3},
    {...base,id:'miner',title:'광산 개발',display_body:'광업 기업의 소식이다.',tickers:['$HBM'],related_sectors:['철강·금속·광물'],sort_timestamp:2},
    {...base,id:'software',title:'소프트웨어 제품',display_body:'새 제품에 HBM과 반도체가 언급되었다.',tickers:['$MSFT'],related_sectors:['AI·소프트웨어'],sort_timestamp:1}
  ];
  w.eval(read('widgets/news/news-data.js'));w.GaemiGTPNewsData.registerReader(()=>rows);
  w.eval(read('js/ticker-marks.js'));w.eval(read('js/first-reply-actions.js'));w.eval(read('js/news-app.js'));
  const realSearchTimeout = w.setTimeout.bind(w);
  w.setTimeout = (fn,ms,...args) => realSearchTimeout(fn,ms===5000?2000:ms,...args);
  const resultIds=()=>[...d.querySelectorAll('[data-chat-news-article]')].map(x=>x.dataset.chatNewsArticle);
  const settle=()=>new Promise(resolve=>setTimeout(resolve,2100));
  w.GaemiGTPApp.showAllNews();
  d.querySelector('[data-chat-news-article="memory"] .fm-news-sector-tags button').click();
  await settle();assert.deepEqual(resultIds(),['memory','gpu']);
  d.querySelector('[data-chat-news-article="memory"] .fm-news-theme-tags button').click();
  await settle();assert.deepEqual(resultIds(),['memory']);
  w.GaemiGTPApp.requestStock('HBM');
  await settle();assert.deepEqual(resultIds(),['memory']);
  w.GaemiGTPApp.requestStock('AI 소프트웨어');
  await settle();assert.deepEqual(resultIds(),['software']);
  w.GaemiGTPApp.requestStock('HBM',{symbol:'HBM',market:'us'});
  await settle();assert.deepEqual(resultIds(),['miner']);
});

test('literal sector and theme queries use the existing main-category filter, not all related tags',async t=>{
  const read=p=>fs.readFileSync(path.join(__dirname,'..','frontend',p),'utf8');
  const dom=new JSDOM(read('index.html'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window,d=w.document;t.after(()=>w.close());
  w.GaemiGTPPageMode='news';w.matchMedia=()=>({matches:true});w.setInterval=()=>0;
  w.fetch=()=>assert.fail('Category search does not fetch anything new');
  w.eval(read('widgets/news/news-widget.js'));
  const base={source:'개미지티피',published_at:new Date().toISOString(),keyword:'소식'};
  let rows=[
    {...base,id:'sector',category:'ETF',main_category:'업종',display_category:'섹터',title:'반도체 지수 움직임',display_body:'반도체 ETF가 상승했다.',related_sectors:['반도체'],sort_timestamp:4},
    {...base,id:'theme',category:'테마',main_category:'테마',display_category:'테마',article_format:'us_theme_close',title:'비트코인 보유기업 강세',display_body:'관련 테마가 상승했다.',related_themes:['비트코인 보유기업'],sort_timestamp:3},
    {...base,id:'stock',category:'제품',main_category:'종목',display_category:'제품',title:'HBM 양산',display_body:'반도체 제품 양산.',tickers:['$000660'],related_sectors:['반도체'],related_themes:['HBM'],sort_timestamp:2},
    {...base,id:'market',category:'지수',main_category:'시장',display_category:'지수',title:'시장 상승',display_body:'시장 상승.',sort_timestamp:1}
  ];
  w.eval(read('widgets/news/news-data.js'));w.GaemiGTPNewsData.registerReader(()=>rows);
  w.eval(read('js/ticker-marks.js'));w.eval(read('js/first-reply-actions.js'));w.eval(read('js/news-app.js'));
  const realSearchTimeout = w.setTimeout.bind(w);
  w.setTimeout = (fn,ms,...args) => realSearchTimeout(fn,ms===5000?2000:ms,...args);
  const ids=()=>[...d.querySelectorAll('[data-chat-news-article]')].map(x=>x.dataset.chatNewsArticle);
  const settle=()=>new Promise(resolve=>setTimeout(resolve,2100));
  for(const term of ['섹터','섹터 분류']){
    w.GaemiGTPApp.requestStock(term);await settle();assert.deepEqual(ids(),['sector'],term);
    assert.equal(d.querySelector('[data-chat-news-article="sector"] .fm-news-category-major').textContent,'섹터');
    assert.equal(d.querySelector('[data-chat-news-article="sector"] .fm-news-category-minor'),null);
  }
  for(const term of ['업종','테마']){w.GaemiGTPApp.requestStock(term);await settle();assert.deepEqual(ids(),['theme'],term);}
  w.GaemiGTPApp.requestStock('HBM');await settle();assert.deepEqual(ids(),['stock']);
  rows=rows.filter(x=>x.id!=='sector');w.GaemiGTPApp.requestStock('섹터');await settle();
  assert.deepEqual(ids(),[]);assert.match(d.getElementById('chatArea').textContent,/관련 뉴스가 없습니다/);
});
