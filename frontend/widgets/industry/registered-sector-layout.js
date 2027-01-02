/* Presentation-only: the HTS broadcast heatmap's squarified layout and
   market-cap readability weights, applied to the existing registered 11 sectors.
   No quote/stock membership changes, no ranking requests. */
(function(){
'use strict';
// Deterministic squarified treemap. Each rectangle exactly fills its parent
// together with its siblings; rank breaks ties, not the latest change percent.
function worst(row,short) {
  const sum=row.reduce((s,x)=>s+x.area,0);
  const areas=row.map(x=>x.area);
  return Math.max(short*short*Math.max(...areas)/(sum*sum),sum*sum/(short*short*Math.min(...areas)));
}
function treemapRects(items,width,height){
  if(!(width>0&&height>0)||!items.length)return [];
  const weight=items.reduce((sum,item)=>sum+item.weight,0);
  if(!(weight>0))return [];
  const queue=items.filter(item=>item.weight>0).map((item,index)=>({item,index,area:item.weight/weight*width*height}))
    .sort((a,b)=>b.area-a.area||a.index-b.index);
  let x=0,y=0,w=width,h=height;
  const rectangles=[];
  while(queue.length&&w>1e-8&&h>1e-8){
    const row=[queue.shift()],short=Math.min(w,h);
    while(queue.length&&worst([...row,queue[0]],short)<=worst(row,short))row.push(queue.shift());
    const rowArea=row.reduce((sum,entry)=>sum+entry.area,0),vertical=w>=h;
    const thickness=queue.length?(vertical?Math.min(w,rowArea/h):Math.min(h,rowArea/w)):(vertical?w:h);
    let offset=0;
    row.forEach((entry,i)=>{
      const side=i===row.length-1?(vertical?h:w)-offset:entry.area/thickness;
      rectangles.push(vertical
        ?{item:entry.item,x,y:y+offset,width:thickness,height:side}
        :{item:entry.item,x:x+offset,y,width:side,height:thickness});
      offset+=side;
    });
    if(vertical){x+=thickness;w-=thickness;}else{y+=thickness;h-=thickness;}
  }
  return rectangles;
}

function broadcastFontSize(width,height){
  if(!(width>0&&height>0))return 10;
  return Math.max(8,Math.min(38,Math.min(width*.22,height*.36)));
}

function weightedGroups(groups,market,capOf,width=960){
  const n=groups.reduce((sum,g)=>sum+g.stocks.length,0);
  const grand=groups.reduce((sum,g)=>sum+g.stocks.reduce((a,s)=>a+capOf(s),0),0);
  if(!n||!(grand>0)||groups.some(g=>!g.stocks.length||g.stocks.some(s=>!(capOf(s)>0))))return [];
  const equal=market==='kr'?.75:width<700?.65:.45;
  return groups.map(group=>{
    const stocks=group.stocks.slice().sort((a,b)=>capOf(b)-capOf(a)).map(stock=>({...stock,weight:equal/n+(1-equal)*capOf(stock)/grand}));
    return {...group,stocks,weight:stocks.reduce((sum,stock)=>sum+stock.weight,0)};
  }).sort((a,b)=>b.weight-a.weight);
}
function compactHeight(width){
  return Math.max(540,Math.round(580*Math.min(1.5,440/Math.max(280,width))));
}
function headerHeight(height){return Math.min(22,Math.max(10,height*.16));}
function fitQuote(name,rate,w,h,measure,domestic=false){
  const chars=[...String(name)],one=[String(name)],mid=Math.ceil(chars.length/2);
  const two=chars.length>=6?[chars.slice(0,mid).join(''),chars.slice(mid).join('')]:null;
  const width=Math.max(1,w-(domestic?6:9)),height=Math.max(1,h-(domestic?4:8));
  const fit=parts=>{
    const nm=Math.max(1,...parts.map(measure)),pct=Math.max(1,measure(rate));
    let r=Math.min(38,width/pct),n=Math.min(38,width/nm);
    if(!domestic){n=r=Math.min(n,r);}
    else n=Math.min(n,r);
    const scale=Math.min(1,height/(1.14*(parts.length*n+(rate?r:0))))*(domestic?1:.91);
    return {text:parts.join('\n'),nameSize:Math.max(1,Math.floor(n*scale*10)/10),rateSize:Math.max(1,Math.floor(r*scale*10)/10)};
  };
  const first=fit(one),second=two?fit(two):null;
  return second&&Math.min(second.nameSize,second.rateSize)>Math.min(first.nameSize,first.rateSize)?second:first;
}
window.GaemiGTPRegisteredSectorLayout=Object.freeze({treemapRects,weightedGroups,compactHeight,headerHeight,fitQuote,broadcastFontSize});
})();
