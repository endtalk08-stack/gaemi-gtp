import { authorizeEditor } from '../_lib/editorial-auth.js';
const headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'};
const reply=(data,status)=>Response.json(data,{status,headers});
export async function onRequest({request,env}) {
 if(!await authorizeEditor(request,env))return reply({ok:false,error:'editor_access_required'},403);
 const path=new URL(request.url).searchParams.get('action');
 if(!((request.method==='GET'&&['snapshot','health'].includes(path))||(request.method==='POST'&&['list','summary'].includes(path))))return reply({ok:false,error:'invalid_request'},400);
 if(!env.REUTERS_TEST)return reply({ok:false,error:'preview_service_unavailable'},503);
 try{
  const result=await env.REUTERS_TEST.fetch(request);
  return new Response(await result.text(),{status:result.status,headers:{...headers,'Content-Type':'application/json; charset=utf-8'}});
 }catch{return reply({ok:false,error:'preview_service_unavailable'},502);}
}
