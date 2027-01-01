// Owner-only research widget endpoint. No access from public news code until cutover.
import {authorizeEditor} from '../_lib/editorial-auth.js';
import {readIndustryRegistry} from '../_lib/industry-registry.js';
const reply=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'private, no-store'}});
export async function serveIndustry({request,env},authorize=authorizeEditor,read=readIndustryRegistry) {
  if(request.method!=='GET')return reply({ok:false},405);
  if(!await authorize(request,env))return reply({ok:false},403);
  const p=new URL(request.url).searchParams,market=p.get('market'),industry=p.get('industry'),sector=p.get('sector'),view=p.get('view');
  if(!['US','KR'].includes(market)||industry && !/^ind_[a-f0-9]{20}$/.test(industry)||sector && !/^[a-z_]{1,40}$/.test(sector)||industry&&sector||view&&!['sectors','industries'].includes(view))return reply({ok:false},400);
  try{
    const r=await read(env);
    const data=industry?r.constituents(market,industry):sector?r.broadIndustries(market,sector):view==='sectors'?r.broadGroups(market):r.groups(market);
    return reply({ok:true,market,snapshot:r.snapshot.snapshot_id,as_of:r.snapshot.retrieved_at,items:data,
      prices_available:false,classification_only:true});
  }catch{return reply({ok:false,error:'registry_unavailable'},503);}
}
export const onRequest=serveIndustry;
