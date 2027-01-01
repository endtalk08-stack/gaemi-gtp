const assert = require('node:assert/strict');
const {readFileSync}=require('node:fs');
const test=require('node:test');
const vm=require('node:vm');
const js=readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js','utf8');
const extract=(from,to)=>js.slice(js.indexOf(from),js.indexOf(to));
const helpers=js.slice(js.indexOf('    const squarify ='),js.indexOf('    const treemapTextEm ='))+
  js.slice(js.indexOf('    const broadcastTreemapPane ='),js.indexOf('    const treemapSizeKey ='));
function fixture(viewport,width,page='broadcast',standard=true){
  const classes=(...names)=>({contains:n=>names.includes(n),toggle(){}});
  const pane={classList:classes(),getBoundingClientRect:()=>({top:0,bottom:975})};
  const card={dataset:{centralWidgetId:'industry'}};
  const dock={lastElementChild:card,children:[card]};
  const list={clientWidth:width,parentElement:{classList:classes(...standard?['industry-sector-us-standard']:[])},
    getBoundingClientRect:()=>({top:50}),closest(selector){return selector==='#mainContent'?pane:selector==='#centralWidgetDockBody'?dock:selector==='[data-central-widget-id="industry"]'?card:null;}};
  const context={window:{innerWidth:viewport,innerHeight:975,GaemiGTPPageMode:page},document:{body:{classList:classes()},getElementById:()=>pane},requestedIndustryHeight:0,TREEMAP_MIN_WIDTH:700,TREEMAP_ASPECT:662/1156,list};
  const api=vm.runInNewContext(helpers+';({mobileUsBandLayout,useMobileUsBands,industryTreemapSize,squarify})',context);
  return {api,list};
}
for(const width of [500,375])test('phone '+width+'px uses four non-overlapping bands with all ten sectors',()=>{
  const {api,list}=fixture(width,width);
  assert.equal(api.useMobileUsBands(list),true);
  const layout=api.mobileUsBandLayout(width);
  assert.equal(api.industryTreemapSize(list).height,layout.height);
  assert.ok(layout.height>975);
  const groups=layout.groups;
  assert.equal(groups.length,10);
  assert.equal(new Set(groups.map(v=>v[0])).size,10);
  assert.deepEqual(Array.from(groups.slice(0,2),v=>v[0]),['information_technology','theme_semiconductors']);
  assert.ok(groups.slice(0,2).every(v=>v[1]===0&&v[3]===width&&v[4]>=230));
  assert.deepEqual(Array.from(new Set(groups.map(v=>v[5]))),[1,2,3,4]);
  for(let i=0;i<groups.length;i++){
    const [key,x,y,w,h]=groups[i];
    assert.ok(x>=0&&y>=0&&x+w<=width+1e-5&&y+h<=layout.height+1e-5,key);
    for(const [,X,Y,W,H] of groups.slice(i+1)){
      assert.ok(Math.min(x+w,X+W)-Math.max(x,X)<1e-5||Math.min(y+h,Y+H)-Math.max(y,Y)<1e-5,'overlap');
    }
    // The same cap-weight squarifier sizes every stock within its original sector.
    const caps=[100,70,30,10].map((value,k)=>({value,k}));
    const cells=api.squarify(caps,0,0,w,h-26);
    assert.equal(cells.length,4);
    assert.equal(new Set(cells.map(cell=>cell.item.k)).size,4);
    for(const cell of cells)assert.ok(Math.abs(cell.w*cell.h/(w*(h-26))-cell.item.value/210)<1e-7);
  }
  const fourth=groups.filter(v=>v[5]===4);
  assert.ok(fourth.every(v=>v[3]>=160));
  assert.equal(new Set(fourth.map(v=>v[2])).size,width<430?3:2);
});
test('desktop, non-broadcast pages and non-standard maps never enter phone layout',()=>{
  const desktop=fixture(1440,1156);
  assert.equal(desktop.api.useMobileUsBands(desktop.list),false);
  assert.equal(desktop.api.industryTreemapSize(desktop.list).height,662);
  for(const [page,standard] of [['news',true],['broadcast',false]]){
    const {api,list}=fixture(500,500,page,standard);
    assert.equal(api.useMobileUsBands(list),false);
  }
});
