"""Read first orders after the exact twelve-item price activation; no WB writes."""
import requests,time
from datetime import datetime,timezone
from china_price_apply import IO
KEY='china_agent:owner_gz12_first_orders:20261203:1458:v1'
def main():
 io=IO()
 if io.get(KEY):return
 out=dict(status='reading',wb_writes=0,telegram_calls=0);assert io.create(KEY,out)
 e=io.get('china_agent:owner_gz12_margin10:20261203:v1:execution');assert e['status']=='done'
 ids={x['nmID'] for x in e['items']};assert len(ids)==12
 out['activation']=e['wb_state']['activationDate']
 out['targets']=[{k:x[k] for k in ('nmID','article','target_cny')} for x in e['items']]
 def wb(path,method='GET',body=None):
  time.sleep(1)
  r=requests.request(method,'https://marketplace-api.wildberries.ru'+path,headers={'Authorization':io.token},json=body,timeout=40)
  if not r.ok:raise RuntimeError('WB read HTTP '+str(r.status_code))
  return r.json()
 orders=[];nxt=0
 start=int(datetime(2026,12,2,21,tzinfo=timezone.utc).timestamp())
 for page in range(100):
  p=wb('/api/v3/orders?limit=1000&next='+str(nxt)+'&dateFrom='+str(start))
  orders+=p.get('orders',[])
  if not p.get('next') or p.get('next')==nxt:break
  nxt=p['next']
 else:raise RuntimeError('Orders pagination incomplete')
 new=wb('/api/v3/orders/new').get('orders',[])
 combined={o['id']:o for o in orders}
 for o in new:
  if o['id'] not in combined:combined[o['id']]=o
 selected=[o for o in combined.values() if o.get('nmId') in ids]
 statuses=[]
 for i in range(0,len(selected),1000):
  statuses+=wb('/api/v3/orders/status','POST',{'orders':[o['id'] for o in selected[i:i+1000]]})['orders']
 out['orders']=selected;out['statuses']=statuses;out['orders_scanned']=len(combined)
 out['warehouses']=wb('/api/v3/warehouses')
 out['prices']=list(io.prices(list(ids)).values())
 out['status']='complete';out['observed_at']=datetime.now(timezone.utc).isoformat();io.put(KEY,out)
 print('Read-only first-order verification complete')
if __name__=='__main__':main()
