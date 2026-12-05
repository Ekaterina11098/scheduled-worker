"""Read current prices, packaged dimensions, CNY COGS and sixty-day settled buyout for three China coats."""
import os,time,requests
from datetime import datetime,timezone
from china_price_apply import IO
from china_moysklad_read import Reader
KEY='china_agent:owner_coat3_breakeven:20261205:v1'
IDS=[2216217906,2216257724,2216045897]
def main():
 io=IO()
 if io.get(KEY):return
 out=dict(status='reading',wb_writes=0,telegram_calls=0,errors={})
 assert io.create(KEY,out)
 ps=io.prices(IDS);out['prices']=list(ps.values());out['prices_at']=datetime.now(timezone.utc).isoformat();io.put(KEY,out)
 articles=[ps[str(n)]['vendorCode'] for n in IDS]
 out['costs']=Reader().stock(articles);io.put(KEY,out)
 cards=[]
 for n in IDS:
  time.sleep(1)
  r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':io.token},json={'settings':{'cursor':{'limit':100},'filter':{'withPhoto':-1,'textSearch':str(n)}}},timeout=40)
  if not r.ok:raise RuntimeError('Content HTTP '+str(r.status_code))
  found=[c for c in r.json().get('cards',[]) if c['nmID']==n];assert len(found)==1
  cards.append({k:found[0].get(k) for k in ('nmID','vendorCode','subjectID','dimensions')})
 out['cards']=cards;io.put(KEY,out)
 try:
  from analytics.mpstats_probe import discover
  from analytics.mpstats_gaps import execute_reads
  found=[]
  tasks=[dict(cabinet='token_3',tool='lk_wb_products',key='owner-coat3-buyout60-dec5',priority=80,arguments=dict(date_from='2026-10-06',date_to='2026-12-04',start_row=0,end_row=1000))]
  def persist(cabinet,obs):
   if cabinet=='token_3' and obs.get('scope_verified')is True and obs.get('status')=='received':found.append(obs)
  def extra(call,checks,known):return execute_reads(call,checks,known,tasks,{},persist,max_requests=1)
  discover(os.environ['MPSTATS_API_TOKEN'],read_checks=True,extra_reader=extra)
  assert len(found)==1,'No complete scoped observation'
  body=found[0].get('data',{}).get('data',{});rows=body.get('data',[])
  assert body.get('need_update')==0 and body.get('total')==len(rows),'MPStats response incomplete or updating'
  fields=['nm_id','sa_name','finished_orders','is_payed','is_not_payed','finish_as_return','is_payed_percent_after_returns','not_finished_orders','orders_count','total_commission_without_spp_in_sales']
  out['buyout']=dict(period_from='2026-10-06',period_to='2026-12-04',all_records=len(rows),rows=[{k:r.get(k) for k in fields} for r in rows if int(r['nm_id']) in IDS],observed_at=datetime.now(timezone.utc).isoformat())
 except Exception as ex:out['errors']['buyout']=str(ex) if isinstance(ex,(AssertionError,ValueError)) else type(ex).__name__
 out['observed_at']=datetime.now(timezone.utc).isoformat();out['status']='complete';io.put(KEY,out)
 print('Three-coat read completed; marketplace writes zero')
if __name__=='__main__':main()
