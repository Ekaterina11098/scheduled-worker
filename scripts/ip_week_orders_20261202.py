"""Owner requested two addressed order summaries. No WB or Telegram."""
import sys,os,json,datetime
sys.path.insert(0,'private-source')
from analytics.collect import database
from analytics.mpstats_probe import discover
from analytics.mpstats_gaps import execute_reads
from analytics.mpstats_recovery import BIDDER
ROOT='ip_agent:week_orders:2026-12-02:v1'
def put(k,v):database('POST','telegram_api_cache',params={'on_conflict':'cache_key'},body=dict(cache_key=k,payload=v,updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),expires_at='2027-12-02T00:00:00Z'))
result=dict(status='reading',results=[],wb_writes=0,telegram_calls=0)
put(ROOT,result)
def saved(cabinet,obs):
 if cabinet!='token_2':raise PermissionError('Cabinet mismatch')
 body=obs.get('data',{}).get('data',{});rows=body.get('data',[])
 v=dict(period=obs['arguments']['date_from'],observed_at=obs.get('observed_at'),status=obs.get('status'),need_update=body.get('need_update'),total=body.get('total'),count=len(rows))
 if obs.get('status')=='received'and body.get('need_update')==0 and body.get('total')==len(rows)and len({r['p_id']for r in rows})==len(rows):
  v.update(orders=sum(r['orders_count']for r in rows),orders_sum=sum(r['orders_sum']for r in rows),fbo=sum(r['stock_api_stock_count']for r in rows),complete=True)
 else:v['complete']=False
 result['results'].append(v);put(ROOT,result)
 database('POST','analytics_snapshots',body=dict(source='mpstats_lk_wb_products',cabinet='token_2',period_from=v['period'],period_to=v['period'],status='complete'if v.get('complete')else'partial',payload=[obs],detail='Owner addressed weekly orders and today; no WB/TG'))
def collect(call,checks,known):
 reqs=[]
 for d in ['2026-11-27','2026-12-02']:
  args=dict(date_from=d,date_to=d,start_row=0,end_row=1500)
  reqs.append(dict(key='token_2:lk_wb_products:'+json.dumps(args,sort_keys=True),cabinet='token_2',tool='lk_wb_products',arguments=args))
 return execute_reads(call,checks,known,reqs,BIDDER,saved,max_requests=2)
try:
 discover(os.environ['MPSTATS_API_TOKEN'],read_checks=True,extra_reader=collect)
 result['status']='complete'if len(result['results'])==2 and all(r.get('complete')for r in result['results'])else'partial'
except Exception as e:result.update(status='attention',error=type(e).__name__)
put(ROOT,result);print(json.dumps(result,ensure_ascii=False))
