const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const {JSDOM} = require('jsdom');
const code = fs.readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8');
const sample = JSON.parse(fs.readFileSync('frontend/widgets/kr-popular/kr-popular-sample.json','utf8'));
const usSample = JSON.parse(fs.readFileSync('frontend/widgets/kr-popular/us-popular-sample.json','utf8'));
const flush = () => new Promise(resolve => setTimeout(resolve, 10));

function open(url) {
  const {window:w} = new JSDOM('<div data-kr-popular-target></div>', {
    url, runScripts:'outside-only', pretendToBeVisual:true
  });
  const calls = [];
  const mount = w.document.querySelector('[data-kr-popular-target]');
  mount.getClientRects = () => [{ width:420, height:600 }];
  w.fetch = async (path, opts) => {
    calls.push([path, opts.signal]);
    return { ok: true, json: async () => path.endsWith('us-popular-sample.json') ? usSample : path.endsWith('.json') ? sample :
      { ...sample, stale:true, items: [{ rank:2, name:'<img>', price:null, change_pct:null }] } };
  };
  w.eval(code);
  return {w,mount,calls};
}

test('PR demo has 10 rows and clearly marks test data', async () => {
  const {w,mount,calls} = open('https://pr-954.gaemigtp-main.pages.dev/broadcast?kr-rank-demo=1');
  try {
    await flush();
    assert.equal(calls[0][0], '/widgets/kr-popular/kr-popular-sample.json');
    assert.equal(mount.querySelectorAll('li').length,10);
    assert.match(mount.textContent,/테스트 데이터/);
    assert.match(mount.textContent,/61,000원/);
    const issue = mount.querySelector('.kr-popular__row:first-child > .kr-popular__issue');
    assert.ok(issue, 'the keyword owns the whole row, not the stock name column');
    assert.match(issue.textContent, /가동 시점도 함께 공개$/);
    assert.equal(mount.querySelector('.kr-popular__row:nth-child(2) .kr-popular__issue').hidden, true);
    assert.doesNotMatch(mount.textContent,/뉴스|더보기/);
  } finally { w.close(); }
});

test('normal host never loads demo data, and hides missing quotes instead of inventing a price', async () => {
  const {w,mount,calls} = open('https://gaemigtp-main.pages.dev/broadcast?kr-rank-demo=1');
  try {
    await flush();
    assert.equal(calls[0][0], '/broadcast-data/popular/kr');
    assert.equal(mount.querySelector('li .market-stock-name').textContent, '<img>');
    assert.equal(mount.querySelectorAll('img').length, 0);
    assert.equal(mount.querySelector('li .kr-popular__price').textContent, '—');
    assert.match(mount.textContent,/이전 데이터/);
    assert.equal(mount.querySelector('.kr-popular__issue').hidden, true);
    mount.remove();
    w.dispatchEvent(new w.Event('gaemi:widget-change'));
    assert.equal(calls[0][1].aborted, true);
  } finally { w.close(); }
});

test('the three-dot menu changes the market, currency, and saved choice without mixing rows', async () => {
  const {w,mount,calls} = open('https://pr-955.gaemigtp-main.pages.dev/broadcast?kr-rank-demo=1');
  try {
    await flush();
    const toggle = mount.querySelector('[data-kr-popular-market-toggle]');
    const menu = mount.querySelector('[data-kr-popular-market-menu]');
    assert.equal(toggle.parentElement.nextElementSibling.dataset.krPopularToggle, '');
    assert.equal(menu.hidden,true);
    toggle.click();
    assert.equal(toggle.getAttribute('aria-expanded'),'true');
    menu.querySelector('[data-kr-popular-market="us"]').click();
    assert.equal(calls[0][1].aborted,true);
    await flush();
    assert.equal(menu.hidden,true);
    assert.equal(w.localStorage.getItem('gaemiGTP_broadcast_popular_market_v1'),'us');
    assert.equal(mount.querySelectorAll('li').length,10);
    assert.match(mount.querySelector('li').textContent,/엔비디아.*\$142\.02/);
    assert.doesNotMatch(mount.textContent,/삼성전자|61,000원/);
    toggle.click();
    assert.equal(menu.querySelector('[data-kr-popular-market="us"]').getAttribute('aria-pressed'),'true');
    w.document.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape'}));
    assert.equal(menu.hidden,true);
    toggle.click();
    menu.querySelector('[data-kr-popular-market="kr"]').click();
    await flush();
    assert.match(mount.querySelector('li').textContent,/삼성전자.*61,000원/);
  } finally { w.close(); }
});
