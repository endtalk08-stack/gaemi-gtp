import test from 'node:test';
import assert from 'node:assert/strict';
import { authorizeEditor } from '../functions/_lib/editorial-auth.js';
import { onRequest } from '../functions/admin/news.js';
import { onRequestGet as getPublic } from '../functions/news/macro/us.js';
import { onRequestGet as getMarket } from '../functions/news/ai/us/market.js';
import { onRequestGet as getHeadlines } from '../functions/news/headlines.js';
import { onRequestGet as getPhoto } from '../functions/news/editorial-photo.js';

const root='https://desk.example.test', issuer='https://newsroom-demo.cloudflareaccess.com', owner='editor@example.test', aud='test-application';
const config={EDITORIAL_HOST:'desk.example.test',EDITORIAL_ACCESS_ISSUER:issuer,EDITORIAL_ACCESS_AUD:aud,EDITORIAL_OWNER_EMAIL:owner};
const alg={name:'RSASSA-PKCS1-v1_5',hash:'SHA-256',modulusLength:2048,publicExponent:new Uint8Array([1,0,1])};
const pair=await crypto.subtle.generateKey(alg,true,['sign','verify']);
const key={...await crypto.subtle.exportKey('jwk',pair.publicKey),kid:'local-test-key',alg:'RS256'};
const encode=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const now=()=>Math.floor(Date.now()/1000);
async function signed(patch={}) {
 const head=encode({alg:'RS256',kid:key.kid}), payload=encode({iss:issuer,aud:[aud],email:owner,exp:now()+60,...patch});
 return head+'.'+payload+'.'+Buffer.from(await crypto.subtle.sign(alg,pair.privateKey,Buffer.from(head+'.'+payload))).toString('base64url');
}
function req(token, data, origin=root, url=root+'/admin/news') {
 const auth=token?{'Cf-Access-Jwt-Assertion':token}:{};
 return new Request(url,data?{method:'POST',headers:{...auth,origin,'Content-Type':'application/json'},body:JSON.stringify(data)}:{headers:auth});
}
test('editor access fails closed for no token, foreign host/origin, non-owner, expired and wrong audience',async()=>{
 const t=await signed(), keys=async()=>[key];
 assert.equal(await authorizeEditor(req(t),config,keys),true);
 assert.equal(await authorizeEditor(req(t,{action:'save'},root),config,keys),true);
 for(const r of [req(null),req(t,{},'https://other.test'),req(t,null,root,'https://public.example.test/admin/news'),
   req(await signed({email:'visitor@example.test'})),req(await signed({exp:now()-1})),req(await signed({aud:['wrong']}))]){
   assert.equal(await authorizeEditor(r,config,keys),false);
 }
});
function bucket() {
 let seq=0;const state=new Map();
 return {state,async get(k){return state.get(k)||null},async put(k,data,options={}){
   const prev=state.get(k),cond=options.onlyIf || {};
   if(cond.etagMatches && prev?.etag!==cond.etagMatches || cond.etagDoesNotMatch==='*' && prev)return null;
   const val={etag:'e'+ ++seq,body:typeof data==='string'?data:new Blob([data]).stream(),async json(){return JSON.parse(data)}};
   state.set(k,val);return val;
 },async delete(k){state.delete(k)}};
}
test('admin draft is private, photos follow publication, edit keeps time, hiding skips only matching article revision',async()=>{
 const fb=bucket(),env={...config,DATA_R2:fb}, when=new Date(Date.now()-3000).toISOString(), latest=new Date().toISOString();
 await fb.put('news/stocks/us/MACROFEED.json',JSON.stringify({ok:true,items:[{
   id:'0123456789abcdef',title:'외신 제목',summary:'외신 본문',headline_keyword:'테스트 외신',published_at:when,source:'FinancialJuice',category:'속보',url:'https://www.financialjuice.com/news/one',tickers:['NVDA'],markets:['나스닥100'],
   related_sectors:['정보기술'],related_sector_ids:['information-technology'],related_themes:['반도체'],related_theme_ids:['semiconductors']
 }]}));
 await fb.put('news/ai/us/MARKET.json',JSON.stringify({ok:true,items:[{
   asset:'nasdaq',status:'ok',lines:['나스닥이 반도체 강세로 상승했다.'],keywords:['반도체 강세'],headline:'반도체 강세',generated_at:when
 }]}));
 const token=await signed(), prev=globalThis.fetch;globalThis.fetch=async()=>Response.json({keys:[key]});
 try{
   assert.equal((await onRequest({request:req(null),env})).status,403);
   const call=async data=>{const r=await onRequest({request:req(token,data),env});const b=await r.json();assert.equal(r.status,200,JSON.stringify(b));return b};
   const auto=(await call()).items.find(r=>r.type==='auto'&&r.source==='FinancialJuice');
   assert.ok(auto);
   assert.deepEqual([auto.related_sectors,auto.related_themes,auto.tickers,auto.markets],[['정보기술'],['반도체'],['NVDA'],['나스닥100']]);
   const photo=Buffer.alloc(40);photo.set([255,216]);photo.set([255,217],38);
   const story={title:'편집국 테스트',body:'직접 쓴 본문입니다.',keyword:'테스트 키워드',category:'종목',photo_b64:photo.toString('base64')};
   const longTitle='길게 작성하는 내 기사 제목 '.repeat(14).trim();
   const draft=(await call({action:'save',...story,title:longTitle,related_sectors:'정보기술, 금융',related_themes:['AI 인프라'],tickers:'nvda, amd',markets:'나스닥100'})).item;
   assert.equal(draft.title,longTitle);
   assert.deepEqual([draft.related_sectors,draft.related_themes,draft.tickers,draft.markets],[['정보기술','금융'],['AI 인프라'],['NVDA','AMD'],['나스닥100']]);
   const publicItems=async()=> (await (await getPublic({env})).json()).items;
   assert.ok(!(await publicItems()).some(r=>r.title===story.title));
   const imageRequest={request:new Request(root+'/news/editorial-photo?id='+draft.photo),env};
   assert.equal((await getPhoto(imageRequest)).status,404);
   const published=(await call({action:'publish',id:draft.id,rev:draft.rev,...story,photo_b64:''})).item;
   const manual=(await publicItems())[0];
   assert.equal(manual.id,draft.id);
   assert.deepEqual([manual.related_sectors,manual.related_themes,manual.tickers,manual.markets],[['정보기술','금융'],['AI 인프라'],['NVDA','AMD'],['나스닥100']]);
   assert.equal((await getPhoto(imageRequest)).status,200);
   const corrected=(await call({action:'correct',id:auto.id,rev:auto.rev,title:'정정된 외신 제목',body:'수정한 본문',keyword:'정정 키워드',related_sectors:'산업재',markets:''})).item;
   const got=(await publicItems()).find(r=>r.title===corrected.title);
   assert.equal(got.published_at,when);
   assert.deepEqual([got.related_sectors,got.related_themes,got.tickers,got.markets],[['산업재'],['반도체'],['NVDA'],[]]);
   assert.equal(got.related_sector_ids,undefined);
   assert.deepEqual(got.related_theme_ids,['semiconductors']);
   assert.deepEqual((await call()).items.find(r=>r.id===auto.id).related_sectors,['산업재']);
   await call({action:'hide',id:published.id,rev:published.rev});
   assert.equal((await getPhoto(imageRequest)).status,404);
   assert.ok(!(await publicItems()).some(r=>r.id===published.id));
   assert.ok((await publicItems()).some(r=>r.id===got.id));
   const headlineItems=async()=> (await (await getHeadlines({env,request:new Request(root+'/news/headlines')})).json()).items;
   assert.equal((await headlineItems())[0].title,'정정 키워드');
   await call({action:'hide',id:corrected.id,rev:corrected.rev});
   assert.deepEqual(await headlineItems(),[]);
   assert.ok(!(await publicItems()).some(r=>r.id===got.id));
   const market=(await call()).items.find(r=>r.source==='시장 AI');
   assert.deepEqual(market.markets,['나스닥100']);
   const taggedMarket=(await call({action:'correct',id:market.id,rev:market.rev,title:market.title,body:market.body,keyword:market.keyword,
     related_sectors:'정보기술',related_themes:'AI 인프라',tickers:'NVDA',markets:'WTI 유가'})).item;
   const [publicMarket]=(await (await getMarket({env})).json()).items;
   assert.deepEqual([publicMarket.related_sectors,publicMarket.related_themes,publicMarket.tickers,publicMarket.markets],[['정보기술'],['AI 인프라'],['NVDA'],['WTI 유가']]);
   await call({action:'hide',id:market.id,rev:taggedMarket.rev});
   assert.deepEqual((await (await getMarket({env})).json()).items,[]);
   await fb.put('news/ai/us/MARKET.json',JSON.stringify({ok:true,items:[{
    asset:'nasdaq',status:'ok',lines:['새로 작성된 시황.'],keywords:['새 시황'],headline:'새 시황',generated_at:latest
   }]}));
   assert.equal((await (await getMarket({env})).json()).items.length,1);
 }finally{globalThis.fetch=prev;}
});
