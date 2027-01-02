/* Fixed domestic broadcast treemap. Only the outer official industry ranks move. */
(function () {
  'use strict';
  const groups = [
    ['반도체','560','split',[['005930','삼성전자'],['000660','SK하이닉스']]],
    ['전자부품·디스플레이','255','top',[['009150','삼성전기'],['066570','LG전자'],['011070','LG이노텍']]],
    ['로봇·자동화','225','left',[['108490','로보티즈','로보|티즈'],['277810','레인보우로봇','레인보우|로봇'],['454910','두산로보틱스','두산|로보틱스']]],
    ['자동차·모빌리티','245','top',[['005380','현대차'],['000270','기아'],['012330','현대모비스','현대|모비스']]],
    ['2차전지','205','vertical',[['373220','LG엔솔'],['006400','삼성SDI']]],
    ['AI·소프트웨어','560','left',[['018260','삼성SDS','삼성|SDS'],['064400','LG CNS'],['307950','현대오토에버','현대|오토에버']]],
    ['전력·전기설비','250','four',[['267260','HD현대일렉','HD현대|일렉'],['010120','LS일렉트릭','LS|일렉트릭'],['298040','효성중공업','효성|중공업'],['015760','한국전력']]],
    ['사이버보안','185','vertical',[['053800','안랩'],['0091L0','엔키화이트햇','엔키|화이트햇']]],
    ['데이터센터 인프라','205','vertical',[['093320','케이아이엔엑스','케이아이|엔엑스'],['000500','가온전선'],['083450','GST']]],
    ['원자력','125','vertical',[['052690','한전기술','한전|기술'],['034020','두산에너빌리티','두산|에너빌리티']]],
    ['지주회사','165','vertical',[['402340','SK스퀘어','SK|스퀘어'],['034730','SK'],['003550','LG']]]
  ];
  const finite = n => typeof n === 'number' && Number.isFinite(n);
  const shortSector = name => ({'로봇·자동화':'로봇','자동차·모빌리티':'자동차','전력·전기설비':'전력설비','데이터센터 인프라':'데이터센터','전자부품·디스플레이':'전자부품','지주회사':'지주사','조선·해양':'조선','방위산업':'방산','커뮤니케이션':'통신·미디어','경기소비재':'경기소비','필수소비재':'필수소비'}[name]||name);
  const fmt = (n, unit='%') => finite(n) ? (n>0?'+':'')+n.toFixed(2)+unit : '—';
  const el = (tag, cls, text) => {const e=document.createElement(tag); e.className=cls; if(text!==undefined)e.textContent=text;return e;};
  const colors = {up:['#35473d','#567556','#6e8e65','#6e8e65'],down:['#4c383e','#814951','#9a555c','#9a555c']};
  function color(e,n,sector=false){
    const mag=Math.abs(n), tier=mag>=(sector?3:5)?3:mag>=2?2:mag>=.75?1:0;
    e.style.backgroundColor=!finite(n)?'#292a2c':n===0?'#343536':colors[n>0?'up':'down'][tier];
    e.style.color=finite(n)&&n!==0?(n<0?'#f3e5e7':'#d6e7d4'):'#efe9dc';
  }
  function tile(name, rate, split, id, price, unit='%'){
    const e=el('div','krbd-tile'); if(id)e.dataset.quoteId=id;
    e.append(el('span','krbd-name',name));
    if(price!==undefined)e.append(el('span','krbd-price',finite(price)?price.toLocaleString('en-US',{maximumFractionDigits:2}):'—'));
    e.append(el('strong','krbd-rate',fmt(rate,unit)));
    e.dataset.label=name;if(split)e.dataset.split=split;
    color(e,rate);return e;
  }
  function resolvedGroups(data){
    const rows=data?.fixed_groups;
    if(data?.fixed_selection_view==='hts-cap30-presentation'&&Array.isArray(rows)){
      const expected=[['반도체',2],['금융·디지털자산',7],['지주·복합기업',4],['정보기술',3],['산업재',3],['소비·유통',3],['에너지·전력',3],['헬스케어',2],['소재·2차전지',2],['커뮤니케이션',1]];
      const seen=new Set(),out=[];
      if(rows.length!==expected.length)return groups;
      for(let i=0;i<expected.length;i++){
        const [label,count]=expected[i],row=rows[i];
        if(row?.label!==label||!Array.isArray(row.stocks)||row.stocks.length!==count)return groups;
        const stocks=[];
        for(const stock of row.stocks){const code=stock?.ticker,name=stock?.name,cap=stock?.market_cap;
          if(typeof code!=='string'||!(/^[0-9][A-Z0-9]{5}$/).test(code)||seen.has(code)||typeof name!=='string'||!name.trim()||!finite(cap)||cap<=0)return groups;
          seen.add(code);stocks.push([code,name,null,cap]);
        }
        out.push([label,'200','top',stocks]);
      }
      return seen.size===30?out:groups;
    }
    const sectorNames=['정보기술','커뮤니케이션','경기소비재','금융','헬스케어','산업재','필수소비재','에너지','기초소재','유틸리티','부동산'];
    if(Array.isArray(rows)&&rows.length===11&&rows.every((r,i)=>r?.label===sectorNames[i])){
      const seen=new Set(),out=[];
      const widths=[390,180,240,220,220,250,205,150,190,170,170];
      for(let i=0;i<11;i++){
        const row=rows[i],count=['에너지','유틸리티','부동산'].includes(row.label)?2:3;
        if(!Array.isArray(row.stocks)||row.stocks.length!==count)return groups;
        const stocks=[];
        for(const stock of row.stocks){
          const code=stock?.ticker,name=stock?.name;
          if(typeof code!=='string'||!(/^[0-9][A-Z0-9]{5}$/).test(code)||seen.has(code)||typeof name!=='string'||!name.trim()||!finite(data.fixed_quotes?.[code]?.change_pct))return groups;
          seen.add(code);stocks.push([code,name,null,finite(stock.market_cap)&&stock.market_cap>0?stock.market_cap:null]);
        }
        out.push([row.label,String(widths[i]),count===2?'vertical':i===0?'left':'top',stocks]);
      }
      return seen.size===30?out:groups;
    }
    if(!Array.isArray(rows)||rows.length!==groups.length)return groups;
    const seen=new Set(),out=[];
    for(let i=0;i<groups.length;i++){
      const original=groups[i],row=rows[i];
      if(row?.label!==original[0]||!Array.isArray(row.stocks)||row.stocks.length!==original[3].length)return groups;
      const stocks=[];
      for(const stock of row.stocks){
        const code=stock?.ticker,name=stock?.name;
        if(typeof code!=='string'||!(/^[0-9][A-Z0-9]{5}$/).test(code)||seen.has(code)||typeof name!=='string'||!name.trim()||!finite(data.fixed_quotes?.[code]?.change_pct))return groups;
        seen.add(code);
        // Reuse the owner's short display names for existing companies.
        stocks.push(original[3].find(x=>x[0]===code)||[code,name]);
      }
      out.push([original[0],original[1],original[2],stocks]);
    }
    return seen.size===30?out:groups;
  }
  function readyStocks(data){return Boolean(data?.fixed_quotes && Object.keys(data.fixed_quotes).some(k=>finite(data.fixed_quotes[k]?.change_pct)));}
  function ready(data){
    return Array.isArray(data?.weak_items) && data.weak_items.length===3 &&
      data.weak_items.every((r,i)=>r.rank===(data.sector_count===17?[17,16,15]:[44,43,42])[i] && typeof r.name==='string' && finite(r.change_pct) &&
        Array.isArray(r.stocks) && r.stocks.every(s=>typeof s.symbol==='string' && typeof s.name==='string' && finite(s.change_pct))) &&
      data.fixed_quotes && Object.keys(data.fixed_quotes).some(k=>finite(data.fixed_quotes[k]?.change_pct));
  }
  function side(rows){
    const s=el('div','krbd-side');
    rows.forEach(r=>{
      const g=el('section','krbd-side-group'), h=el('header','krbd-side-head');
      h.append(el('span','krbd-side-heading-text',shortSector(r.name)+' '+fmt(r.change_pct)));
      h.title=r.name+' · '+r.market_name;color(h,r.change_pct,true);g.append(h);
      const stocks=el('div','krbd-side-stocks');
      for(let k=0;k<3;k++){
        const st=r.stocks[k];const t=tile(st?.name||'—',st?.change_pct);
        if(st)t.dataset.rankKey=r.code+'|'+st.symbol;
        // Clip only the text while it rolls, not the colored stock box.
        for(const text of [...t.children]){
          const mask=el('span','krbd-side-roll-mask');
          mask.style.display='grid';mask.style.overflow='hidden';mask.style.maxWidth='100%';
          text.before(mask);mask.append(text);
        }
        stocks.append(t);
      }
      g.append(stocks);s.append(g);
    });return s;
  }
  function groupRow(groups,quotes,stocksOnly=false){
    const row=el('div','krbd-group-row');
    row.style.gridTemplateColumns=groups.map(g=>'minmax(0,'+g[1]+'fr)').join(' ');
    for(const [name,,layout,stocks] of groups){
      const g=el('section','krbd-group'),h=el('header','krbd-group-head',shortSector(name)),grid=el('div','krbd-stock-grid');
      h.title=name;grid.dataset.shape=layout;
      for(const [id,label,split] of stocks){
        const t=tile(label,quotes[id]?.change_pct,split,id),rate=t.querySelector('.krbd-rate');
        rate.classList.toggle('krbd-rate-float',finite(quotes[id]?.change_pct));
        const phase=[...id].reduce((a,ch)=>a+ch.charCodeAt(0),0)%12;
        t.style.setProperty('--krbd-float-delay',(-phase*.3)+'s');
        grid.append(t);
      }
      g.append(h,grid);
      row.append(g);
    }return row;
  }
  const registeredLayouts=new WeakMap();
  const krShortNames={373220:'LG엔솔',207940:'삼성바이오',329180:'HD현대중공업',402340:'SK스퀘어', '012450':'한화에어로',105560:'KB금융','034020':'두산에너빌리티',267260:'HD현대일렉트릭','003670':'포스코퓨처엠','010120':'LS일렉트릭','018260':'삼성SDS','005490':'포스코홀딩스',316140:'우리금융',138040:'메리츠금융','035420':'네이버'};
  // The HTS presentation includes combined groups that have no matching
  // official sector index. Use the displayed members' cap-weighted return
  // from the existing fixed quote payload, never an unrelated ETF or a new request.
  function updatePresentationHeading(row,quotes){
    let total=0,weighted=0,complete=true;
    for(const stock of row.stocks){
      const rate=quotes?.[stock.id]?.change_pct,cap=stock.cap;
      if(!finite(rate)||!finite(cap)||cap<=0){complete=false;break;}
      total+=cap;weighted+=cap*rate;
    }
    const value=complete&&total>0?weighted/total:null;
    const label=row.head.querySelector('.krbd-group-label'),rate=row.head.querySelector('.krbd-group-rate');
    if(!label||!rate)return false;
    const next=fmt(value),changed=rate.textContent!==next;
    rate.textContent=next;
    row.head.title=row.label+' · 표시 종목 시가총액 가중 등락률'+(finite(value)?' '+next:' (시세 미확인)');
    color(row.head,value,true);
    return changed;
  }
  function registeredCenter(center,selected,quotes,htsPresentation=false){
    const layout=window.GaemiGTPRegisteredSectorLayout;
    if(!layout||(!htsPresentation&&selected.length!==11)||(htsPresentation&&selected.length!==10)||!selected.every(g=>g[3].every(s=>finite(s[3])&&s[3]>0)))return false;
    const rows=layout.weightedGroups(selected.map(g=>({label:g[0],stocks:g[3].map(([id,label,split,cap])=>({id,label:krShortNames[id]||label,fullName:label,cap}))})),'kr',s=>s.cap);
    if(rows.length!==selected.length)return false;
    if(htsPresentation)center.dataset.htsCapMap='true';
    center.classList.add('krbd-cap-center');
    for(const row of rows){
      const group=el('section','krbd-group'),head=el('header','krbd-group-head',htsPresentation?row.label:shortSector(row.label)),grid=el('div','krbd-stock-grid');
      head.title=row.label;group.title=row.label;group.dataset.sectorName=row.label;
      row.element=group;row.grid=grid;row.head=head;
      if(htsPresentation){
        head.replaceChildren(el('span','krbd-group-label',row.label),document.createTextNode(' '),el('span','krbd-group-rate'));
        head.querySelector('.krbd-group-rate').style.marginLeft='.3em';
        updatePresentationHeading(row,quotes);
      }
      for(const stock of row.stocks){
        const t=tile(stock.label,quotes?.[stock.id]?.change_pct,null,stock.id);t.title=stock.fullName+' · '+stock.id+' · '+fmt(quotes[stock.id]?.change_pct);stock.element=t;
        grid.append(t);
      }
      group.append(head,grid);center.append(group);
    }
    registeredLayouts.set(center,rows);return true;
  }
  function fitRegistered(root){
    const center=root.querySelector('.krbd-cap-center'),rows=registeredLayouts.get(center),layout=window.GaemiGTPRegisteredSectorLayout;
    if(!center||!rows||!layout)return false;
    const w=center.clientWidth,h=center.clientHeight;if(!(w>0&&h>0))return true;
    let ctx;try{ctx=document.createElement('canvas').getContext('2d');}catch(_){}
    const f=window.getComputedStyle(center).fontFamily||'sans-serif';
    if(ctx)ctx.font='700 100px '+f;
    const measure=text=>ctx?ctx.measureText(String(text)).width/100:[...String(text)].reduce((sum,ch)=>sum+(/[가-힣]/.test(ch)?1:.64),0);
    const place=(node,r)=>{node.style.left=r.x+'px';node.style.top=r.y+'px';node.style.width=Math.max(0,r.width-1)+'px';node.style.height=Math.max(0,r.height-1)+'px';};
    let boxes=layout.treemapRects(rows,w,h);
    if(center.dataset.htsCapMap==='true'&&w<700){
      // Match the existing four vertical broadcast clusters; every group and stock still uses verified cap weights.
      const bands=[['반도체','금융·디지털자산'],['지주·복합기업','정보기술','산업재'],['소비·유통','에너지·전력'],['헬스케어','소재·2차전지','커뮤니케이션']];
      const total=rows.reduce((n,row)=>n+row.weight,0);let y=0;boxes=[];
      bands.forEach((labels,index)=>{
        const groupRows=rows.filter(row=>labels.includes(row.label));
        if(!groupRows.length)return;
        const bandH=index===bands.length-1?h-y:h*groupRows.reduce((n,row)=>n+row.weight,0)/total;
        for(const box of layout.treemapRects(groupRows,w,bandH)){box.item.element.dataset.htsBand=String(index+1);boxes.push({...box,y:box.y+y});}
        y+=bandH;
      });
    }else for(const row of rows)delete row.element.dataset.htsBand;
    for(const box of boxes){
      const group=box.item,head=Math.round(layout.headerHeight(box.height));
      place(group.element,box);group.element.style.setProperty('--krbd-cap-head',head+'px');
      group.head.style.fontSize=Math.max(1,Math.floor(Math.min(15,(head-2)/1.12,(box.width-5)/Math.max(1,measure(group.head.textContent)))))+'px';
      for(const cell of layout.treemapRects(group.stocks,Math.max(0,box.width-1),Math.max(0,box.height-head-1))){
        const stock=cell.item,t=stock.element,rate=t.querySelector('.krbd-rate'),name=t.querySelector('.krbd-name');place(t,cell);
        if(center.dataset.htsCapMap==='true'){
          // Same independent single-line sizing as the HTS sample; long names do not shrink the percentage.
          const space=Math.max(1,cell.width-6),available=Math.max(1,cell.height-7);
          const pct=Math.min(38,space/Math.max(1,measure(rate.textContent))*.96);
          const nm=Math.min(38,pct,space/Math.max(1,measure(stock.label))*.96);
          const scale=Math.min(1,available/(1.14*(nm+pct)));
          name.textContent=stock.label;name.style.whiteSpace='nowrap';name.style.fontSize=Math.max(1,Math.floor(nm*scale*10)/10)+'px';rate.style.fontSize=Math.max(1,Math.floor(pct*scale*10)/10)+'px';
        }else{
          const fit=layout.fitQuote(stock.label,rate.textContent,cell.width,cell.height,measure,true);
          name.textContent=fit.text;name.style.fontSize=fit.nameSize+'px';rate.style.fontSize=fit.rateSize+'px';
        }
      }
    }
    return true;
  }
  const market=[['sox','반도체'],['nasdaq','나스닥 선물'],['kospi','코스피'],['kosdaq','코스닥'],['usdkrw','달러/원'],['btc-krw','비트코인'],['wti','유가'],['gold','금']];
  let marketQuotes={}, lastRead=0, pending=null, observer=null;
  function fit(root){
    if(!root.isConnected)return;
    if(root.classList.contains('krbd-cap-treemap')&&fitRegistered(root))return;
    const compact=root.clientWidth>0&&root.clientWidth<700, minFont=compact?6:10;
    root.classList.toggle('krbd-compact',compact);
    let canvas;
    try{canvas=document.createElement('canvas').getContext('2d');}catch(_){return;}
    if(!canvas)return;
    // Keep the six industry labels on one line, without ranking prefixes.
    // Measure against the actual font rather than a character-count estimate.
    const widthAt=(e,text,size)=>{
      canvas.font='700 '+size+'px '+(window.getComputedStyle(e).fontFamily||'sans-serif');
      return canvas.measureText(text).width;
    };
    const fitWidth=(e,text,limit,max)=>{
      let size=Math.max(minFont,Math.floor(max));
      while(size>minFont&&widthAt(e,text,size)>limit)size--;
      return size;
    };
    for(const head of root.querySelectorAll('.krbd-side-head')){
      const width=head.clientWidth-4,height=head.clientHeight-2;
      if(width<=0||height<=0)continue;
      const whole=head.textContent,parts=whole.split(/\s+/),wide=parts.reduce((a,b)=>widthAt(head,a,12)>widthAt(head,b,12)?a:b,'');
      const maxOne=Math.max(4,Math.floor(height/1.04));
      let one=maxOne;while(one>4&&widthAt(head,whole,one)>width)one--;
      let two=Math.max(4,Math.floor(height/2.08));while(two>4&&widthAt(head,wide,two)>width)two--;
      const wrap=compact&&parts.length===2&&two>one;
      head.style.fontSize=(wrap?two:one)+'px';head.style.whiteSpace=wrap?'normal':'nowrap';head.style.overflowWrap='normal';
    }
    for(const t of root.querySelectorAll('.krbd-tile')){
      const name=t.querySelector('.krbd-name'),price=t.querySelector('.krbd-price'),rate=t.querySelector('.krbd-rate');
      const w=t.clientWidth-(compact?2:10),h=t.clientHeight-(compact?2:8);if(w<=0||h<=0)continue;
      if(price){
        // Market values are secondary; spend the available room on movement.
        const rs=fitWidth(rate,rate.textContent,w,Math.min(100,h/2.52));
        const ns=fitWidth(name,t.dataset.label,w,rs*.90);
        const ps=fitWidth(price,price.textContent,w,rs*.43);
        name.style.fontSize=ns+'px';price.style.fontSize=ps+'px';rate.style.fontSize=rs+'px';
        continue;
      }
      // One font size for the stock name AND the signed return. A long
      // name can use two balanced lines rather than making the return tiny.
      const candidate=parts=>{
        const widest=Math.max(widthAt(rate,rate.textContent,100),...parts.map(part=>widthAt(name,part,100)))/100;
        return Math.max(minFont,Math.floor(Math.min(96,w/Math.max(1,widest),(h-3)/(1.05*(parts.length+1)))));
      };
      const label=t.dataset.label, letters=[...label], mid=Math.ceil(letters.length/2);
      const balanced=letters.length>=6?[letters.slice(0,mid).join('').trim(),letters.slice(mid).join('').trim()]:null;
      const split=t.dataset.split?.split('|')||balanced;
      const single=[label], one=candidate(single), two=split?candidate(split):0;
      const parts=two>one?split:single;
      let size=Math.max(one,two);
      name.textContent=parts.join('\n');
      name.style.fontSize=rate.style.fontSize=size+'px';
      // Real rendered widths include tabular digits and the actual font.
      while(size>minFont&&(rate.getBoundingClientRect().width>t.clientWidth-4||name.getBoundingClientRect().width>t.clientWidth-4)){
        name.style.fontSize=rate.style.fontSize=(--size)+'px';
      }
    }
  }
  function applyMarket(root){
    for(const [id] of market){
      if(id==='kospi'||id==='kosdaq')continue;
      const t=root.querySelector('[data-quote-id="'+id+'"]');if(!t)continue;
      const q=marketQuotes[id];if(!q){t.querySelector('.krbd-price').textContent='—';t.querySelector('.krbd-rate').textContent='—';color(t,null);t.title='확인된 시세 없음';continue;}
      t.querySelector('.krbd-price').textContent=finite(q.price)?q.price.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
      t.querySelector('.krbd-rate').textContent=fmt(q.changePct);
      color(t,q.changePct);t.title=(q.closed?'확인된 마감 시세 · ':q.fresh===false?'마지막 확인 시세 · 갱신 지연 · ':'')+(q.asOf?'기준 '+q.asOf:'');
    }fit(root);
  }
  async function json(url){const r=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(7000)});if(!r.ok)throw Error('quote');return r.json();}
  const val=v=>v!=null&&v!==''&&Number.isFinite(Number(v))?Number(v):null;
  function validTick(t){
    if(val(t?.mid)<=0||val(t?.dayDiffPercent)===null)return false;
    if(t.marketState==='closed')return true;
    const raw=t.timestamp, ts=val(raw), at=ts!==null?(ts<1e12?ts*1000:ts):Date.parse(raw);
    const age=val(t.quoteAgeSeconds);
    return t.stale!==true&&(age!==null?age>=0&&age<=90:Number.isFinite(at)&&Date.now()-at>=-5000&&Date.now()-at<=90000);
  }
  function applyVisibleMarket(root){
    if(root.isConnected&&root.dataset.layout==='broadcast-dashboard'&&!root.closest('[hidden]'))applyMarket(root);
  }
  async function readMarkets(root){
    if(pending){applyVisibleMarket(root);await pending;applyVisibleMarket(root);return;}
    if(Date.now()-lastRead<45000){applyVisibleMarket(root);return;}
    lastRead=Date.now();
    // Keep verified values while requests are running. Paint each completed
    // feed independently so a slow provider cannot delay the other assets.
    const publish=(id,q)=>{if(finite(q.price)&&q.price>0&&finite(q.changePct)){
      marketQuotes[id]={...q,asOf:q.asOf||new Date().toISOString()};applyVisibleMarket(root);
    }};
    pending=Promise.allSettled([
      (async()=>{const q=await window.GaemiGTPPerpetualWidgets?.broadcastNasdaqQuote?.();if(q)publish('nasdaq',q);})(),
      (async()=>{const d=await json('/market/us-etf-quotes?indicator=sox');if(!d.ok||d.indicator!=='sox'||!finite(d.price)||d.price<=0||d.stale)return;
        publish('sox',{price:d.price,changePct:d.change_pct,asOf:d.as_of});})(),
      (async()=>{const d=await json('/market/bitcoin?currency=KRW');if(d.ok&&d.currency==='KRW'&&val(d.price)>0&&Date.now()-Date.parse(d.quote_at)<90000&&Date.now()-Date.parse(d.quote_at)>=-5000)publish('btc-krw',{price:val(d.price),changePct:val(d.change_pct),asOf:d.quote_at});})(),
      (async()=>{const d=await json('https://biquote.io/api/latest?symbols=USOIL');
        const t=d.USOIL;if(validTick(t))publish('wti',{price:val(t.mid),changePct:val(t.dayDiffPercent),asOf:t.timestamp});})(),
      (async()=>{
        const adapter=window.GaemiGTPMarketQuoteWidgets;
        const publishShared=quotes=>{for(const id of ['usdkrw','gold'])if(quotes?.[id])publish(id,quotes[id]);};
        publishShared(adapter?.broadcastSnapshot?.());
        publishShared(await adapter?.readBroadcastQuotes?.());
      })()
    ]).finally(()=>{pending=null;});
    await pending;applyVisibleMarket(root);
  }
  function updateFixedQuotes(root,data){
    if(!root?.isConnected || root.dataset.layout!=='broadcast-dashboard' || !(root.classList.contains('krbd-stocks-only')?readyStocks(data):ready(data)))return false;
    // A temporarily stale response cannot clear a verified live quote.
    if(data.dashboard_stale)return true;
    const actual=[...root.querySelectorAll('.krbd-stock-grid [data-quote-id]')].map(e=>e.dataset.quoteId);
    const expected=resolvedGroups(data).flatMap(g=>g[3].map(x=>x[0]));
    const capMap=root.classList.contains('krbd-cap-treemap');
    if(actual.length!==expected.length||(capMap?actual.slice().sort().some((x,i)=>x!==expected.slice().sort()[i]):actual.some((x,i)=>x!==expected[i])))return false;
    if(capMap){const next=resolvedGroups(data).flatMap(g=>g[3].map(s=>s[0]+':'+s[3])).sort().join('|');if(next!==root.dataset.capSignature)return false;}
    let refit=false;
    for(const t of root.querySelectorAll('.krbd-stock-grid [data-quote-id]')){
      const q=data.fixed_quotes[t.dataset.quoteId], rate=t.querySelector('.krbd-rate');
      if(!finite(q?.change_pct)||!rate)continue;
      const next=fmt(q.change_pct);
      if(rate.textContent===next)continue;
      refit ||= next.length>rate.textContent.length;
      rate.textContent=next;
      refit ||= rate.getBoundingClientRect().width>t.clientWidth-4;
      rate.classList.add('krbd-rate-float');
      color(t,q.change_pct);
    }
    const center=root.querySelector('.krbd-cap-center[data-hts-cap-map="true"]');
    if(center)for(const row of registeredLayouts.get(center)||[])refit=updatePresentationHeading(row,data.fixed_quotes)||refit;
    if(refit)fit(root);
    return true;
  }
  // Yesterday's typography roll: out above, back in from below.
  // One complete rank group on each side every five seconds (1→2→3).
  // The displayed text, signed background and data polling never change.
  let sideRollTimer=0,sideRollRoot=null,sideRollIndex=0;
  function rollSideText(root,index){
    if(!root?.isConnected || document.hidden || root.dataset.layout!=='broadcast-dashboard' ||
       window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
    for(const side of root.querySelectorAll('.krbd-side')){
      const rankGroups=[...side.querySelectorAll('.krbd-side-group')];
      if(!rankGroups.length)continue;
      const rank=rankGroups[index%rankGroups.length];
      const parts=rank.querySelectorAll('.krbd-side-heading-text,[data-rank-key] .krbd-name,[data-rank-key] .krbd-rate');
      [...parts].forEach((part,i)=>{
        if(!part.animate)return;
        part.animate([
          {transform:'translateY(0)',opacity:1,offset:0,easing:'cubic-bezier(.4,0,.7,.3)'},
          {transform:'translateY(-115%)',opacity:0,offset:.40},
          {transform:'translateY(115%)',opacity:0,offset:.41,easing:'cubic-bezier(.2,.8,.2,1)'},
          {transform:'translateY(0)',opacity:1,offset:1}
        ],{duration:1400,delay:i*65,easing:'linear',fill:'none'});
      });
    }
  }
  function startSideRoll(root){
    if(sideRollRoot===root && sideRollTimer)return;
    stopSideRoll();
    if(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
    sideRollRoot=root;sideRollIndex=0;
    sideRollTimer=setInterval(()=>{
      rollSideText(root,sideRollIndex);sideRollIndex=(sideRollIndex+1)%3;
    },5000);
  }
  function stopSideRoll(){clearInterval(sideRollTimer);sideRollTimer=0;sideRollRoot=null;}
  function paint(root,data,stocksOnly=false){
    const before=new Map([...root.querySelectorAll('[data-rank-key]')].map(t=>[t.dataset.rankKey,t.getBoundingClientRect()]));
    root.dataset.layout='broadcast-dashboard';
    root.classList.toggle('krbd-stocks-only',stocksOnly);
    root.classList.remove('krbd-cap-treemap');
    const center=el('div','krbd-center'),top=el('div','krbd-markets'),selected=resolvedGroups(data);
    if(stocksOnly){
      stopSideRoll();
      const responsive=registeredCenter(center,selected,data.fixed_quotes,data.fixed_selection_view==='hts-cap30-presentation');
      if(responsive){root.classList.add('krbd-cap-treemap');root.dataset.capSignature=selected.flatMap(g=>g[3].map(s=>s[0]+':'+s[3])).sort().join('|');}
      else{delete root.dataset.capSignature;center.append(groupRow(selected.slice(0,5),data.fixed_quotes,true),groupRow(selected.slice(5),data.fixed_quotes,true));}
      root.replaceChildren(center);fit(root);
      if(typeof ResizeObserver!=='undefined'){observer?.disconnect();observer=new ResizeObserver(()=>fit(root));observer.observe(root);}
      return;
    }
    for(const [id,name] of market){
      const b=data.benchmarks.find(x=>x.id===id),q=marketQuotes[id];
      const t=tile(name,b?.change_pct??q?.changePct,undefined,id,b?.price??q?.price??null);top.append(t);
    }
    const empty=el('div','krbd-market-placeholder','X');empty.setAttribute('aria-label','미연결 시장지표');top.append(empty);
    center.append(top,groupRow(selected.slice(0,5),data.fixed_quotes),groupRow(selected.slice(5),data.fixed_quotes));
    root.replaceChildren(side(data.items.slice(0,3)),center,side(data.weak_items));
    fit(root);
    if(typeof ResizeObserver!=='undefined'){observer?.disconnect();observer=new ResizeObserver(()=>fit(root));observer.observe(root);}
    if(!data.stale&&!data.dashboard_stale&&!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches){
      for(const t of root.querySelectorAll('[data-rank-key]')){const b=before.get(t.dataset.rankKey),a=t.getBoundingClientRect();if(b&&a.width&&a.height&&(a.x!==b.x||a.y!==b.y)&&t.animate)t.animate([{transform:`translate(${b.x-a.x}px,${b.y-a.y}px)`},{transform:'none'}],{duration:850,easing:'ease-out'});}
    }
    startSideRoll(root);
    void readMarkets(root);
  }
  function stop(){stopSideRoll();observer?.disconnect();observer=null;}
  window.GaemiGTPKrBroadcastDashboard={ready,readyStocks,paint,stop,groups,prefetch:readMarkets,updateFixedQuotes};
})();
