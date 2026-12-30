export function morningState(now,reviews,questions) {
 const local=new Date(now.getTime()+3*3600000), minute=local.getUTCHours()*60+local.getUTCMinutes();
 const day=local.toISOString().slice(0,10);
 const done=s=>s?.status==='complete'&&s.summary?.status==='confirmed'&&['token_1','token_2','token_3'].every(c=>s.scopes?.[c]?.status==='complete');
 return {day,status:done(reviews)&&done(questions)?'complete':minute>=450&&minute<780?'requested':'outside_window',version:2,checked_at:now.toISOString(),delivery_mode:'durable-request-native-github-auth',github_requests:0,wb_requests:0,telegram_sends:0};
}
export async function checkMorning(sql,now,verify=false){
 const day=new Date(now.getTime()+3*3600000).toISOString().slice(0,10);
 const ids=['reviews-morning:'+day,'questions-morning:'+day];
 const rows=await sql`select id,payload from review_approval.events where id=any(${ids}::text[])`;
 const value=id=>{const p=rows.find(r=>r.id===id)?.payload??{};return typeof p==='string'?JSON.parse(p):p;};
 const result=morningState(now,value(ids[0]),value(ids[1]));
 if(result.status==='requested'&&!verify){
  const request={status:'requested',day,created_at:now.toISOString(),controller:'review-morning-watchdog.yml'};
  await sql`insert into review_approval.events(id,payload) values (${'morning-collection-request:'+day},${JSON.stringify(request)}) on conflict(id) do nothing`;
 }
 await sql`insert into review_approval.events(id,payload) values ('morning-clock:health:v1',${JSON.stringify(result)}) on conflict(id) do update set payload=excluded.payload`;
 return result;
}
