import {serverKey,databaseHeaders} from "./supabase-auth.js";
import {TRADE_METRICS,FUNNEL_METRICS,validatedAnalytics,metricValues,unavailableReason,retryWaitMs} from "./analytics-contract.js";

const AUTH_HASH="e14276fadca442cacdfa1c87f1df7ba7e15790b6950ec8fffe73653b79c3ba47";
const ACCOUNT="VESCHI";
const FUNNEL=FUNNEL_METRICS;
const sleep=(ms)=>new Promise(r=>setTimeout(r,ms));
Deno.serve(async(req)=>{
 const reply=(x,status=200)=>Response.json(x,{status,headers:{"Cache-Control":"no-store"}});
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(req.headers.get("x-ozon-bridge-token")||"")))).map(v=>v.toString(16).padStart(2,"0")).join("");
 if(req.method!=="POST"||hash!==AUTH_HASH)return reply({error:"unauthorized"},401);
 let input;try{input=await req.json()}catch{return reply({error:"invalid_json"},400)}
 const url=Deno.env.get("SUPABASE_URL"),key=serverKey(name=>Deno.env.get(name));
 if(!url||!key)return reply({error:"required_secret_missing"},503);
 if(input.mode==="supabase_key_probe"){
  try{
   const r=await fetch(url+"/rest/v1/ozon_analytics_runs?select=id&limit=0",{headers:databaseHeaders(key),signal:AbortSignal.timeout(15000)});
   await r.text();
   return reply({key_type:key.startsWith("sb_secret_")?"new_secret":"legacy",read_http:r.status,data_output:false},r.ok?200:503);
  }catch{return reply({error:"database_probe_failed"},503);}
 }
 const offset=input.day_offset??1;
 if(!Number.isInteger(offset)||offset<0||offset>89)return reply({error:"invalid_day_offset"},400);
 const today=new Date().toLocaleDateString("en-CA",{timeZone:"Europe/Moscow"});
 const date=input.date??new Date(Date.parse(today+"T12:00:00Z")-offset*86400000).toISOString().slice(0,10);
 if(!/^20\d\d-\d\d-\d\d$/.test(date)||date>today||Date.parse(date)<Date.parse(today)-89*86400000)return reply({error:"date_out_of_range"},400);
 const run=crypto.randomUUID(),start=Date.now();
 const client=Deno.env.get("OZON_CLIENT_ID")?.trim(),apiKey=Deno.env.get("OZON_API_KEY")?.trim();
 if(!url||!key||!client||!apiKey)return reply({error:"required_secret_missing"},503);
 async function db(path,method="GET",body){
  const r=await fetch(url+"/rest/v1/"+path,{method,headers:databaseHeaders(key),body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(15000)});
  const text=await r.text();if(!r.ok)throw Error("database_"+r.status+"_"+text.slice(0,300));return text?JSON.parse(text):null;
 }
 const claimed=await db("rpc/ozon_analytics_claim","POST",{p_run_id:run});
 if(!claimed)return reply({status:"skipped_overlap"},409);
 let summary={calendar:"Ozon API calendar date; raw requested/returned periods retained",preliminary:date===today,sources:{},products:0,queries:0,gaps:[]};
 let lastCall=0;
 async function save(table,rows){for(let i=0;i<rows.length;i+=300)await db(table,"POST",rows.slice(i,i+300))}
 async function capability(endpoint,metric,status,detail={}){
  await save("ozon_analytics_capabilities",[{account:ACCOUNT,endpoint,metric,status,detail,checked_at:new Date().toISOString()}]);
 }
 async function api(endpoint,body){
  for(let attempt=0;attempt<3;attempt++){
   if(Date.now()-start>110000)throw Error("time_budget_exceeded");
   await sleep(Math.max(0,2200-(Date.now()-lastCall)));lastCall=Date.now();
   const r=await fetch("https://api-seller.ozon.ru"+endpoint,{method:"POST",headers:{"Client-Id":client,"Api-Key":apiKey,"Content-Type":"application/json"},body:JSON.stringify(body),signal:AbortSignal.timeout(20000)});
   let data;try{data=await r.json()}catch{data={error:"non_json_response"}}
   await save("ozon_analytics_raw",[{run_id:run,report_date:date,endpoint,request:body,response:data,http_status:r.status}]);
   if((r.status===429||r.status>=500)&&attempt<2){
    const wait=retryWaitMs(r.headers,attempt);
    if(Date.now()-start+wait+20000>110000)return {status:r.status,data};
    await sleep(wait);continue;
   }
   return {status:r.status,data};
  }
 }
 function ok(r,path){if(r.status!==200)throw Error(path+":"+r.status+":"+JSON.stringify(r.data).slice(0,300));return r.data}
 function row(source,sku,offer,name,metrics,query=""){return {account:ACCOUNT,report_date:date,source,sku:String(sku),query_text:query,offer_id:offer??null,name:name??null,metrics,missing_fields:Object.keys(metrics).filter(k=>metrics[k]===null),run_id:run,updated_at:new Date().toISOString()}}
 try{
  await save("ozon_analytics_runs",[{id:run,account:ACCOUNT,report_date:date,status:"running",summary}]);
  const caps=await db("ozon_analytics_capabilities?account=eq.VESCHI&select=endpoint,metric,status,detail,checked_at")||[];
  const recentCap=(endpoint,metric)=>caps.find(c=>c.endpoint===endpoint&&c.metric===metric&&Date.now()-Date.parse(c.checked_at)>=0&&Date.now()-Date.parse(c.checked_at)<6*3600000);
  let ids=[],cursor="";
  for(let page=0;page<30;page++){
   const d=ok(await api("/v3/product/list",{filter:{visibility:"ALL"},last_id:cursor,limit:1000}),"product_list").result;
   ids.push(...d.items.map(p=>p.product_id));
   if(d.items.length<1000||!d.last_id||d.last_id===cursor)break;cursor=d.last_id;if(page===29)throw Error("catalog_pagination_limit");
  }
  let products=[];
  for(let i=0;i<ids.length;i+=1000)products.push(...ok(await api("/v3/product/info/list",{product_id:ids.slice(i,i+1000)}),"product_info").items);
  const map=new Map();
  for(const p of products){
   const skus=[p.sku,...(p.sources||[]).map(s=>s.sku),...(p.stocks?.stocks||[]).map(s=>s.sku)].filter(Boolean);
   for(const sku of skus)map.set(String(sku),p);
  }
  await save("ozon_analytics_catalog",[...map].map(([sku,p])=>({account:ACCOUNT,snapshot_date:today,sku,offer_id:p.offer_id,product_id:p.id,payload:p,run_id:run,updated_at:new Date().toISOString()})));
  summary.products=products.length;
  const tradeCap=recentCap("/v1/analytics/data","__trade_extended__");
  let metrics=tradeCap?.status==="unavailable_response"?["revenue","ordered_units"]:TRADE_METRICS;
  if(metrics.length===2)summary.gaps.push({source:"trade_metrics",reason:{...tradeCap.detail,cached:true}});
  let sales=[],offset=0;
  for(let page=0;page<50;page++){
   let response=await api("/v1/analytics/data",{date_from:date,date_to:date,metrics,dimension:["sku"],filters:[],sort:[],limit:1000,offset});
   let shortened=false;
   if(response.status===200){try{validatedAnalytics(response.data.result,metrics)}catch{shortened=true}}
   if(page===0&&([400,403].includes(response.status)||shortened)&&metrics.length>2){
    summary.gaps.push({source:"trade_metrics",reason:shortened?{http_status:200,classification:"unsupported_metric_response",requested:metrics,returned_metric_count:response.data.result?.totals?.length??null}:unavailableReason(response)});
    await capability("/v1/analytics/data","__trade_extended__","unavailable_response",summary.gaps.at(-1).reason);
    metrics=["revenue","ordered_units"];
    response=await api("/v1/analytics/data",{date_from:date,date_to:date,metrics,dimension:["sku"],filters:[],sort:[],limit:1000,offset});
   }
   const r=ok(response,"sales");
   validatedAnalytics(r.result,metrics);
   for(const p of r.result.data){
    if(p.metrics?.length!==metrics.length||p.metrics.some(x=>x!==null&&typeof x!=="number"))throw Error("sales_metric_length");
    const sku=p.dimensions[0].id,prod=map.get(sku);
    sales.push(row("sales",sku,prod?.offer_id,p.dimensions[0].name,metricValues(p.metrics,metrics)));
   }
   if(r.result.data.length<1000)break;offset+=1000;if(page===49)throw Error("sales_pagination_limit");
  }
  await save("ozon_analytics_daily",sales);summary.sources.sales={complete:true,rows:sales.length,metrics};
  const missingSales=[...new Set(sales.flatMap(r=>r.missing_fields))];if(missingSales.length)summary.gaps.push({source:"sales",missing:missingSales});
  for(const m of metrics)await capability("/v1/analytics/data",m,"available");
  const skus=[...map.keys()];
  for(const [source,endpoint,field,size] of [
   ["search_products","/v1/analytics/product-queries","items",1000],
   ["search_queries","/v1/analytics/product-queries/details","queries",100]
  ]){
   let out=[],gated={},complete=true;
   try{
    const cap=recentCap(endpoint,"__access__");
    if(cap?.status==="premium_period_denied"&&cap.detail?.report_date===date)throw Error(source+": cached access denial for "+date+"; automatic recheck in at most six hours");
    for(let batch=0;batch<skus.length;batch+=1000){
     for(let page=0;page<100;page++){
      const body={date_from:date+"T00:00:00Z",date_to:date+"T23:59:59Z",skus:skus.slice(batch,batch+1000),page,page_size:size,sort_by:"BY_SEARCHES",sort_dir:"DESCENDING",...(source==="search_queries"?{limit_by_sku:15}:{})};
      const result=await api(endpoint,body);
      if(result.status!==200)await capability(endpoint,"__access__",result.status===403?"premium_period_denied":"request_failed",{report_date:date,http_status:result.status,response:result.data});
      const r=ok(result,source);
      if(!Array.isArray(r[field]))throw Error(source+"_schema");
      for(const p of r[field]){
       const prod=map.get(String(p.sku));
       const names=source==="search_queries"?["unique_search_users","unique_view_users","position","view_conversion","gmv","order_count","currency","query_index"]:["unique_search_users","unique_view_users","position","view_conversion","gmv","currency"];
       const values=Object.fromEntries(names.map(k=>[k,p[k]??null]));
       for(const [k,v] of Object.entries(values))gated[k]=(gated[k]||false)||v!==null;
       out.push(row(source,p.sku,p.offer_id??prod?.offer_id,p.name??prod?.name,values,p.query||""));
      }
      if(page+1>=(r.page_count??1))break;
      if(page===99)throw Error(source+"_pagination_limit");
     }
    }
    // Snapshot rows are immutable per run; an empty successful response remains a recorded empty source.
    const rawCount=out.length;
    const unique=new Map();
    for(const x of out)unique.set(JSON.stringify([x.sku,x.query_text]),x);
    out=[...unique.values()];
    await save("ozon_analytics_daily",out);
    summary.sources[source]={complete:true,rows:out.length,raw_rows:rawCount,duplicates_removed:rawCount-out.length,per_sku_query_limit:source==="search_queries"?15:null};
    await capability(endpoint,"__access__","available_for_period",{report_date:date});
    summary.queries+=source==="search_queries"?out.length:0;
    for(const [metric,present] of Object.entries(gated))await capability(endpoint,metric,present?"available":"null_in_response",{report_date:date});
    const missing=Object.entries(gated).filter(([,v])=>!v).map(([k])=>k);
    if(missing.length)summary.gaps.push({source,missing});
   }catch(e){complete=false;summary.sources[source]={complete:false,error:String(e)};summary.gaps.push({source,error:String(e)})}
  }
  try{
  // A single separately validated probe prevents silent relabelling of shortened metric arrays.
  const funnelCap=recentCap("/v1/analytics/data","hits_view_search");
  const cachedProbe=funnelCap&&["rejected_deprecated","metric_or_subscription_unavailable"].includes(funnelCap.status);
  const probe=cachedProbe?{status:400,data:{code:3,message:"Metric unavailable on latest verified request; scheduled capability recheck within six hours"}}:
   await api("/v1/analytics/data",{date_from:date,date_to:date,metrics:["hits_view_search"],dimension:["sku"],filters:[],sort:[],limit:1000,offset:0});
  if(probe.status===200&&Array.isArray(probe.data.result?.totals)&&probe.data.result.totals.length===1){
   let funnel=[];
   for(let i=0;i<FUNNEL.length;i+=14){
    const names=FUNNEL.slice(i,i+14);let off=0;
    for(let page=0;page<50;page++){
     const r=ok(await api("/v1/analytics/data",{date_from:date,date_to:date,metrics:names,dimension:["sku"],filters:[],sort:[],limit:1000,offset:off}),"funnel");
     for(const p of validatedAnalytics(r.result,names)){
      const sku=p.dimensions[0].id,prod=map.get(sku);
      let previous=funnel.find(x=>x.sku===sku);
      const values=Object.fromEntries(names.map((m,j)=>[m,p.metrics[j]??null]));
      if(previous)Object.assign(previous.metrics,values);else funnel.push(row("funnel",sku,prod?.offer_id,p.dimensions[0].name,values));
     }
     if(r.result.data.length<1000)break;off+=1000;if(page===49)throw Error("funnel_pagination_limit");
    }
   }
   for(const r of funnel)r.missing_fields=Object.keys(r.metrics).filter(k=>r.metrics[k]===null);
   await save("ozon_analytics_daily",funnel);summary.sources.funnel={complete:true,rows:funnel.length};
   const missing=[...new Set(funnel.flatMap(r=>r.missing_fields))];if(missing.length)summary.gaps.push({source:"funnel",missing});
   for(const metric of FUNNEL)await capability("/v1/analytics/data",metric,"available");
  }else{
   const reason=unavailableReason(probe);
   if(!cachedProbe)await capability("/v1/analytics/data","hits_view_search",probe.status===400?"metric_or_subscription_unavailable":"unavailable",reason);
   if(cachedProbe)reason.cached=true;
   summary.sources.funnel={complete:false,reason};summary.gaps.push({source:"funnel",reason});
  }
  }catch(e){summary.sources.funnel={complete:false,error:String(e)};summary.gaps.push({source:"funnel",error:String(e)})}
  const status=summary.gaps.length?"success_with_gaps":"success";
  await db("ozon_analytics_runs?id=eq."+run,"PATCH",{finished_at:new Date().toISOString(),status,summary});
  return reply({run_id:run,status,report_date:date,summary});
 }catch(e){
  await db("ozon_analytics_runs?id=eq."+run,"PATCH",{finished_at:new Date().toISOString(),status:"failed",summary,error:String(e)}).catch(()=>{});
  return reply({run_id:run,status:"failed",error:String(e)},500);
 }finally{await db("ozon_analytics_leases?account=eq.VESCHI&run_id=eq."+run,"DELETE").catch(()=>{})}
});
