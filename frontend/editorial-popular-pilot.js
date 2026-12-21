(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const open = $('open-popular-pilot'), dialog = $('popular-pilot-dialog'), dates = $('popular-pilot-date');
  if (!open || !dialog || !dates) return;
  const status = $('popular-pilot-status'), list = $('popular-pilot-results');
  const stamp = new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
  let requestId = 0;
  const node = (tag, value) => {const el=document.createElement(tag);el.textContent=value;return el;};
  async function load(day) {
    const id = ++requestId;
    status.textContent = '결과 불러오는 중…';
    list.replaceChildren();
    dates.disabled = true;
    try {
      const query = new URLSearchParams({view:'popular-analysis'});
      if (day) query.set('day',day);
      const res = await fetch('/admin/news?' + query,{cache:'no-store',credentials:'same-origin'});
      if (id !== requestId) return;
      if (res.status === 403) {status.textContent='관리자 로그인 후 볼 수 있어요.';return;}
      if (!res.ok) throw Error('unavailable');
      const data = await res.json();
      if (id !== requestId) return;
      if (!data?.ok || !Array.isArray(data.rows)) throw Error('unavailable');
      dates.replaceChildren(...(data.sessions || data.days.map(value=>({value,label:value}))).map(({value,label})=>new Option(label,value)));
      if (data.day) dates.value = data.day;
      dates.disabled = dates.options.length < 2;
      status.textContent = data.rank_as_of ? stamp.format(new Date(data.rank_as_of)) + ' 인기순위 기준' +
        (data.limited ? ' · AI 한도로 일부만 분석' : '') : '아직 분석 결과가 없어요.';
      for (const row of data.rows) {
        const el=node('li','');
        const rank=node('span',String(row.rank).padStart(2,'0')+' '+row.name+(row.direction ? ' · '+row.direction : ''));
        const key=node('strong',row.keyword || (row.state==='match_pending' ? '종목 매칭 확인 전' : row.state==='flat' ? '보합' : '키워드 없음'));
        el.append(rank,key);
        if (Array.isArray(row.lines) && row.lines.length) {
          const article = node('div','');
          article.className = 'editorial-pilot-summary';
          for (const line of row.lines) article.append(node('p',line));
          el.append(article);
        }
        if (row.sources?.length) {
          const detail=node('details','');
          detail.append(node('summary','원문 '+row.sources.length+'건'));
          const sources=node('ul','');
          for (const source of row.sources) {
            let url;
            try {url=new URL(source.url);} catch {continue;}
            if (!['http:','https:'].includes(url.protocol)) continue;
            const li=node('li',''), link=node('a',source.title);
            link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';
            li.append(link);sources.append(li);
          }
          detail.append(sources);el.append(detail);
        }
        list.append(el);
      }
    } catch {if (id === requestId) {status.textContent='결과를 불러오지 못했어요.';dates.disabled=dates.options.length<2;}}
  }
  open.addEventListener('click',()=>{if(!dialog.open)dialog.showModal();void load();});
  $('close-popular-pilot').addEventListener('click',()=>dialog.close());
  dates.addEventListener('change',()=>void load(dates.value));
  dialog.addEventListener('close',()=>{requestId++;});
})();
