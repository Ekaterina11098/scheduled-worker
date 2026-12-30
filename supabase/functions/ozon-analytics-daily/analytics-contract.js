export const TRADE_METRICS=["revenue","ordered_units","delivered_units","returns","cancellations"];
export const FUNNEL_METRICS=["hits_view_search","hits_view_pdp","hits_view","hits_tocart_search","hits_tocart_pdp","hits_tocart","session_view_search","session_view_pdp","session_view","conv_tocart_search","conv_tocart_pdp","conv_tocart","position_category"];
export function validatedAnalytics(result,names){
 if(!Array.isArray(result?.data)||!Array.isArray(result?.totals)||result.totals.length!==names.length)throw Error("analytics_metric_schema");
 for(const p of result.data){
  if(!Array.isArray(p.metrics)||p.metrics.length!==names.length||p.metrics.some(v=>v!==null&&typeof v!=="number")||!p.dimensions?.[0]?.id)throw Error("analytics_metric_schema");
 }
 return result.data;
}
export function metricValues(values,names){return Object.fromEntries(names.map((m,i)=>[m,values[i]??null]));}
export function unavailableReason(r){
 return {http_status:r.status,code:r.data?.code??null,message:r.data?.message??"Unrecognized API response",classification:r.status===403?"subscription_or_permission_required":r.status===400?"metric_or_subscription_unavailable":"provider_unavailable"};
}
export function retryWaitMs(headers,attempt,now=Date.now()){
 const raw=headers.get("Retry-After");const seconds=Number(raw);
 const wait=raw?(Number.isFinite(seconds)?seconds*1000:Date.parse(raw)-now):0;
 return Math.max(2500*(attempt+1),Number.isFinite(wait)?wait:0);
}

