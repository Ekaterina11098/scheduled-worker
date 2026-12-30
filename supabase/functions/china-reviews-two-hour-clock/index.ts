import postgres from 'https://deno.land/x/postgresjs@v3.4.5/mod.js';
import { checkMorning } from './morning.mjs';
import { dueSlot, completeBoth } from './policy.mjs';
const expected='3af262a9e683f61e876fcbe7cf076db728d4b4f1515c7f554f702303990638db';
Deno.serve(async req=>{
 if(req.method!=='POST')return new Response('Method',{status:405});
 const key=req.headers.get('x-china-clock-key')??'';
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(key)))).map(x=>x.toString(16).padStart(2,'0')).join('');
 if(!key||hash!==expected)return new Response('Unauthorized',{status:401});
 const db=Deno.env.get('SUPABASE_DB_URL');
 if(!db)return new Response('Configuration',{status:503});
 const sql=postgres(db,{max:1,prepare:false,idle_timeout:1,connect_timeout:10});
 try{
  let body={};try{body=await req.json();}catch{}
  const now=new Date(),slot=dueSlot(now),day=slot.slice(0,10);
  await checkMorning(sql,now,body.verify===true);
  const ids=['reviews-china-two-hour:'+day,'reviews-china-two-hour:'+day+':summary:'+slot,'questions-china-two-hour:'+day,'questions-china-two-hour:'+day+':summary:'+slot];
  const rows=await sql`select id,payload from review_approval.events where id=any(${ids}::text[])`;
  const value=id=>{const p=rows.find(r=>r.id===id)?.payload??{};return typeof p==='string'?JSON.parse(p):p;};
  const complete=completeBoth(...ids.map(value),slot);
  const result={status:complete?'complete':'queued',slot,delivery_mode:'durable-request-native-github-auth',version:3,checked_at:now.toISOString(),github_requests:0,wb_requests:0,telegram_sends:0};
  if(!complete && body.verify!==true){
   const request={status:'requested',slot,created_at:now.toISOString(),scope:'token_3:feedbacks,questions'};
   await sql`insert into review_approval.events(id,payload) values (${'china-collection-request:'+slot},${JSON.stringify(request)}) on conflict(id) do nothing`;
  }
  await sql`insert into review_approval.events(id,payload) values ('china-reviews-clock:health:v1',${JSON.stringify(result)}) on conflict(id) do update set payload=excluded.payload`;
  return Response.json({...result,verify:body.verify===true});
 }catch{return new Response('Durable clock state unavailable',{status:503});}
 finally{await sql.end({timeout:1});}
});
