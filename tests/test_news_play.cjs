// Chat Play (news-play.js): reads the articles on screen in order, with the shared reader.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

function el(attrs = {}) {
  const node = {
    attrs: { ...attrs }, classes: new Set(), title: '', isConnected: true, scrolled: 0, children: [],
    getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; },
    setAttribute(n, v) { this.attrs[n] = String(v); },
    removeAttribute(n) { delete this.attrs[n]; },
    hasAttribute(n) { return n in this.attrs; },
    classList: null,
    querySelectorAll(sel) { return this.children.filter(c => sel === '[data-chat-play-icon]' && c.hasAttribute('data-chat-play-icon')); },
    scrollIntoView() { this.scrolled++; },
    closest(sel) { return (sel === '[data-chat-play]' && this.hasAttribute('data-chat-play')) || (sel === '[data-home-news-skip]' && this.hasAttribute('data-home-news-skip')) ? this : null; }
  };
  node.classList = { toggle(c, on) { on ? node.classes.add(c) : node.classes.delete(c); }, contains: c => node.classes.has(c) };
  return node;
}

function setup(articleTexts) {
  const timers = [];
  const listeners = {};
  const winListeners = {};
  const spoken = [];
  let current = null;
  const reader = {
    speak(text, opts) {
      if (current) { const old = current; current = null; old.opts.onEnd?.('stopped'); }
      if (!String(text).trim()) return false;
      current = { text, opts };
      spoken.push(text);
      return true;
    },
    stop() { if (current) { const old = current; current = null; old.opts.onEnd?.('stopped'); } },
    finish(reason = 'done') { const job = current; current = null; job.opts.onEnd?.(reason); }
  };
  const button = el({ 'data-chat-play': '' });
  const homeButton = el({ 'data-chat-play': '', 'data-home-chat-play': '' });
  const previous = el({'data-home-news-skip':'previous'}); previous.disabled = true;
  const next = el({'data-home-news-skip':'next'}); next.disabled = true;
  const playIcon = el({ 'data-chat-play-icon': 'play' });
  const stopIcon = el({ 'data-chat-play-icon': 'stop' });
  stopIcon.classes.add('hidden');
  button.children = [playIcon, stopIcon];
  let articles = articleTexts.map(text => ({ article: el({ 'data-chat-news-article': '1' }), text, item: { keyword: text + ' 키워드' } }));
  let homeArticles = [];
  let showAllCalls = 0, subscriptions = 0;
  const captions = [], homeFlags = [];
  const allNodes = () => [button, ...articles.map(a => a.article)];
  const win = {
    speechSynthesis: { speak() {} },
    SpeechSynthesisUtterance: function (t) { this.text = t; },
    GaemiGTPReplySpeech: reader,
    GaemiGTPNewsWidget: {
      showChatCaption(item, home) { captions.push(item ? item.keyword : null); homeFlags.push(Boolean(home)); return true; },
      hideChatCaption() { captions.push('hide'); }
    },
    GaemiGTPNewsData: { subscribe(){ subscriptions++; return ()=>{subscriptions--;}; } },
    GaemiGTPApp: {
      getNewsArticlesForPlay: () => articles,
      getHomeNewsArticlesForPlay: () => homeArticles,
      showAllNews() { showAllCalls++; win.dispatch('gaemi:news-search'); }
    },
    addEventListener(n, fn) { (winListeners[n] ||= []).push(fn); },
    dispatch(n) { (winListeners[n] || []).forEach(fn => fn()); }
  };
  const doc = {
    querySelectorAll(sel) {
      if (sel === '[data-chat-play]') return [button,homeButton];
      if (sel === '[data-home-news-skip]') return [previous,next];
      if (sel === '[data-chat-news-reading]') return allNodes().filter(n => n.hasAttribute('data-chat-news-reading'));
      return [];
    },
    addEventListener(n, fn) { (listeners[n] ||= []).push(fn); }
  };
  const ctx = { window: win, document: doc,
    setTimeout(fn) { timers.push(fn); return timers.length; }, clearTimeout() {} };
  vm.runInNewContext(fs.readFileSync('frontend/js/news-play.js', 'utf8'), ctx);
  const click = (home=false) => listeners.click.forEach(fn => fn({ target: home ? homeButton : button, preventDefault() {} }));
  const skip = node => listeners.click.forEach(fn => fn({target:node,preventDefault(){}}));
  const flush = () => { while (timers.length) timers.shift()(); };
  return { win, button, homeButton, previous, next, skip, homeFlags, subscriptions:()=>subscriptions, setHomeArticles:a=>{homeArticles=a;}, playIcon, stopIcon, reader, spoken, click, flush,
    captions, articles: () => articles, setArticles: a => { articles = a; }, showAllCalls: () => showAllCalls };
}

test('reads every article on screen top to bottom, marking each, then resets', () => {
  const f = setup(['첫 기사', '둘째 기사', '셋째 기사']);
  f.click();
  assert.equal(f.button.getAttribute('aria-pressed'), 'true');
  assert.ok(f.playIcon.classes.has('hidden') && !f.stopIcon.classes.has('hidden'), 'shows ■ while reading');
  assert.equal(f.articles()[0].article.getAttribute('data-chat-news-reading'), 'true');
  for (let i = 0; i < 3; i++) { f.reader.finish('done'); f.flush(); }
  assert.deepEqual(f.spoken, ['첫 기사', '둘째 기사', '셋째 기사']);
  assert.ok(f.articles().every(a => a.article.scrolled === 1));
  assert.equal(f.button.getAttribute('aria-pressed'), 'false');
  assert.ok(!f.playIcon.classes.has('hidden') && f.stopIcon.classes.has('hidden'), 'back to ▶');
  assert.ok(f.articles().every(a => !a.article.hasAttribute('data-chat-news-reading')));
});

test('the list is fixed when pressed; new articles do not reorder the reading', () => {
  const f = setup(['A', 'B']);
  f.click();
  f.setArticles([{ article: el(), text: 'NEW' }, ...f.articles()]);
  f.reader.finish('done'); f.flush();
  assert.deepEqual(f.spoken, ['A', 'B']);
});

test('pressing again stops; pressing ▶ again starts from the top', () => {
  const f = setup(['A', 'B', 'C']);
  f.click();
  f.reader.finish('done'); f.flush();
  f.click();
  assert.equal(f.button.getAttribute('aria-pressed'), 'false');
  f.flush();
  assert.deepEqual(f.spoken, ['A', 'B']);
  f.click();
  assert.equal(f.spoken.at(-1), 'A');
});

test("an article's own speaker or a new search stops Play", () => {
  const f = setup(['A', 'B']);
  f.click();
  f.reader.speak('기사 스피커', {}); // another reader takes over
  f.flush();
  assert.equal(f.button.getAttribute('aria-pressed'), 'false');
  assert.deepEqual(f.spoken, ['A', '기사 스피커']);
  f.click();
  f.win.dispatch('gaemi:news-search');
  assert.equal(f.button.getAttribute('aria-pressed'), 'false');
});

test('a voice error stops with a message instead of racing through the list', () => {
  const f = setup(['A', 'B']);
  f.click();
  f.reader.finish('error'); f.flush();
  assert.deepEqual(f.spoken, ['A']);
  assert.match(f.button.title, /읽기 중단/);
});

test('with no news on screen it opens the all-news list and reads it', () => {
  const f = setup([]);
  f.click();
  assert.equal(f.showAllCalls(), 1);
  assert.equal(f.button.getAttribute('aria-pressed'), 'true', 'its own all-news search does not stop it');
  f.setArticles([{ article: el(), text: '전체 첫 기사' }]);
  f.flush();
  assert.deepEqual(f.spoken, ['전체 첫 기사']);
});

test('home play reads snapshot and caption without opening the news list; both buttons stop together', () => {
  const f=setup([]);
  f.click(true);
  assert.equal(f.showAllCalls(),0);
  assert.equal(f.subscriptions(),1);
  f.setHomeArticles([{article:null,text:'홈 기사',item:{keyword:'홈 키워드'}}]);
  f.flush();
  assert.deepEqual(f.spoken,['홈 기사']);
  assert.equal(f.subscriptions(),0);
  assert.deepEqual(f.captions,['홈 키워드']);
  assert.equal(f.homeButton.getAttribute('aria-pressed'),'true');
  assert.equal(f.button.getAttribute('aria-pressed'),'true');
  f.click(true);
  assert.equal(f.homeButton.getAttribute('aria-pressed'),'false');
  assert.equal(f.button.getAttribute('aria-pressed'),'false');
  assert.equal(f.captions.at(-1),'hide');
});

test('home previous and next use the same fixed queue and cancel only the current utterance', () => {
  const f = setup([]);
  f.setHomeArticles(['A','B','C'].map(text=>({article:null,text,item:{keyword:text}})));
  f.click(true);
  assert.equal(f.previous.disabled,true);
  assert.equal(f.next.disabled,false);
  f.skip(f.next);
  assert.deepEqual(f.spoken,['A','B']);
  assert.equal(f.previous.disabled,false);
  f.skip(f.previous);
  assert.deepEqual(f.spoken,['A','B','A']);
  assert.deepEqual(f.homeFlags,[true,true,true]);
  f.click(true);
  assert.equal(f.previous.disabled,true);
  assert.equal(f.next.disabled,true);
  assert.equal(f.captions.at(-1),'hide');
});

test('page wiring: button beside the light/dark button in the Chat header, scripts loaded', () => {
  const html = fs.readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /<button type="button" data-chat-play [^>]*>.*data-lucide="play".*data-lucide="square".*<\/button>\s*<button type="button" onclick="toggleTheme\(\)"/);
  assert.equal((html.match(/data-chat-play /g) || []).length, 1, 'Chat header only');
  assert.match(html, /<script src="js\/news-play\.js\?v=/);
  assert.ok(html.indexOf('js/reply-speech.js') < html.indexOf('js/news-play.js'));
  assert.match(fs.readFileSync('frontend/js/news-app.js', 'utf8'), /getNewsArticlesForPlay/);
});

test('each article shows its own keyword caption while read, and it goes down after it and on stop', () => {
  const f = setup(['A', 'B']);
  f.click();
  assert.deepEqual(f.captions, ['A 키워드']);
  f.reader.finish('done'); f.flush();
  assert.deepEqual(f.captions, ['A 키워드', 'hide', 'B 키워드']);
  f.click();   // ■
  assert.equal(f.captions.at(-1), 'hide');
  f.captions.length = 0;
  f.click();
  f.reader.speak('기사 스피커', {});   // an article's own speaker takes over
  assert.deepEqual(f.captions, ['A 키워드', 'hide']);
});

test('broadcast top play delegates to shared live engine, not browser voice or chat search',()=>{
  const button=el({'data-chat-play':''});let handler,starts=0,stops=0,active=false;
  const win={GaemiGTPPageMode:'broadcast',GaemiGTPNewsWidget:{
    toggleHeaderBroadcast(){starts++;active=!active;},
    stopBroadcastReading(){stops++;active=false;},isHeaderLiveActive(){return active;},updateHeaderBroadcastUI(){}
  },addEventListener(){}};
  const doc={addEventListener(n,fn){if(n==='click')handler=fn;}};
  vm.runInNewContext(fs.readFileSync('frontend/js/news-play.js','utf8'),{window:win,document:doc});
  handler({target:button,preventDefault(){}});
  assert.equal(starts,1);assert.equal(win.GaemiGTPNewsPlay.isPlaying(),true);
  win.GaemiGTPNewsPlay.stop();assert.equal(stops,1);
});

test('home playback shows only the first saved sector and theme per article; clears on skip, stop, and non-home playback',()=>{
  const {JSDOM}=require('jsdom');
  const dom=new JSDOM('<div id="mainHeroView"><div class="gaemi-home-search"><div data-home-news-caption hidden></div></div></div><button data-chat-play data-home-chat-play></button><button data-home-news-skip="next"></button>',{runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;
  w.GaemiGTPPageMode='news';w.speechSynthesis={speak(){}};w.SpeechSynthesisUtterance=function(){};
  w.GaemiGTPReplySpeech={speak(){return true},stop(){}};
  w.GaemiGTPNewsWidget={showChatCaption(){return true},hideChatCaption(){}};
  w.GaemiGTPNewsData={subscribe:()=>()=>{}};
  const rows=[{text:'A',item:{related_sectors:['반도체','다른 섹터'],related_themes:['HBM']}},
    {text:'B',item:{related_themes:['로보택시']}},{text:'C',item:{}}];
  w.GaemiGTPApp={getHomeNewsArticlesForPlay:()=>rows,getNewsArticlesForPlay:()=>rows};
  w.eval(fs.readFileSync('frontend/js/news-play.js','utf8'));
  const tag=k=>d.querySelector('[data-home-play-tag="'+k+'"]').textContent;
  const node=()=>d.querySelector('[data-home-play-taxonomy]');
  const skip=()=>d.querySelector('[data-home-news-skip]').click();
  w.GaemiGTPNewsPlay.toggle(true);
  assert.equal(tag('sector'),'반도체');assert.equal(tag('theme'),'HBM');assert.equal(node().hidden,false);
  skip();assert.equal(tag('sector'),'');assert.equal(tag('theme'),'로보택시');
  skip();assert.equal(node().hidden,true);assert.equal(tag('theme'),'');
  w.GaemiGTPNewsPlay.stop();assert.equal(node().hidden,true);
  w.GaemiGTPNewsPlay.toggle(true);assert.equal(node().hidden,false);
  w.GaemiGTPNewsPlay.stop();assert.equal(node().hidden,true);
  w.GaemiGTPNewsPlay.toggle(false);assert.equal(node().hidden,true);
  w.GaemiGTPNewsPlay.stop();dom.window.close();
});
