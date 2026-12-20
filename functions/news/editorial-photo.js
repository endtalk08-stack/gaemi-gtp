import { readDesk, photoPublished, PHOTO_PREFIX, IMAGE_ID } from '../_lib/editorial-store.js';
export async function onRequestGet({request,env}) {
  const id=new URL(request.url).searchParams.get('id') || '';
  const fail=()=>new Response('Not found',{status:404,headers:{'Cache-Control':'no-store'}});
  if(!IMAGE_ID.test(id)) return fail();
  try {
    const {value}=await readDesk(env);
    if(!photoPublished(value,id)) return fail();
    const obj=await env.DATA_R2.get(PHOTO_PREFIX + id);
    return obj?new Response(obj.body,{headers:{
      'Content-Type':'image/jpeg','X-Content-Type-Options':'nosniff', 'Cache-Control':'no-store',
      'Content-Security-Policy':"default-src 'none'; sandbox"
    }}):fail();
  } catch(_) {return fail();}
}
