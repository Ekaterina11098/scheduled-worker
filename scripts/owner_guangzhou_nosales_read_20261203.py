"""Read exact Guangzhou warehouse evidence; no marketplace writes or messages."""
import requests,time
from datetime import datetime,timezone
from china_price_apply import IO
from china_moysklad_read import Reader
from moysklad_warehouses import select_store
KEY='china_agent:owner_guangzhou_nosales:20261203:reserve_v2'
def main():
 io=IO();ms=Reader();out={'status':'reading','wb_writes':0,'moysklad_writes':0,'telegram_calls':0}
 if io.get(KEY):return
 assert io.create(KEY,out)
 store=select_store(ms.pages('/entity/store',{}),'guangzhou');href=store['meta']['href']
 out['ms_store']={k:store.get(k) for k in ('id','name')}
 rows=ms.pages('/report/stock/all',{'filter':'store='+href+';stockMode=all;quantityMode=all'})
 out['stock']=[{k:r.get(k) for k in ('article','code','name','stock','reserve','quantity','price')} for r in rows if float(r.get('stock') or 0)>0];io.put(KEY,out)
 cards=[];cursor={'limit':100}
 for page in range(100):
  time.sleep(1)
  r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':io.token},json={'settings':{'sort':{'ascending':True},'cursor':cursor,'filter':{'withPhoto':-1}}},timeout=40)
  if not r.ok:raise RuntimeError('WB content read HTTP '+str(r.status_code))
  p=r.json();cards+=p.get('cards',[])
  if p['cursor']['total']<100:break
  cursor={k:p['cursor'][k] for k in ('updatedAt','nmID')};cursor['limit']=100
 else:raise RuntimeError('Catalogue pagination not exhausted')
 assert len(cards)>300
 out['cards']=[{k:c.get(k) for k in ('nmID','vendorCode','subjectID','dimensions','sizes')} for c in cards]
 def wb(path,method='GET',body=None):
  time.sleep(.8);r=requests.request(method,'https://marketplace-api.wildberries.ru'+path,headers={'Authorization':io.token},json=body,timeout=40)
  if not r.ok:raise RuntimeError('WB warehouse read HTTP '+str(r.status_code))
  return r.json()
 warehouses=wb('/api/v3/warehouses');matched=[w for w in warehouses if w['id']==2373413];assert len(matched)==1
 out['wb_store']=matched[0]
 skus=list(dict.fromkeys(sku for c in out['cards'] for z in c.get('sizes',[]) for sku in z.get('skus',[])))
 out['wb_stock']=[]
 for i in range(0,len(skus),1000):out['wb_stock']+=wb('/api/v3/stocks/2373413','POST',{'skus':skus[i:i+1000]})['stocks']
 orders=[];nxt=0
 for page in range(100):
  p=wb('/api/v3/orders?limit=1000&next='+str(nxt)+'&dateFrom='+str(int(time.time())-30*86400))
  orders+=p.get('orders',[])
  if not p.get('next') or p.get('next')==nxt:break
  nxt=p['next']
 else:raise RuntimeError('Order pagination not exhausted')
 orders=[o for o in orders if o.get('warehouseId')==2373413]
 statuses=[]
 for i in range(0,len(orders),1000):
  statuses+=wb('/api/v3/orders/status','POST',{'orders':[o['id'] for o in orders[i:i+1000]]})['orders']
 out['orders']=orders;out['order_statuses']=statuses
 out['new_orders']=wb('/api/v3/orders/new').get('orders',[])
 prices=[]
 for offset in range(0,20000,1000):
  p=io.wb('/api/v2/list/goods/filter?limit=1000&offset='+str(offset))['listGoods'];prices+=p
  if len(p)<1000:break
 out['prices']=prices;out['observed_at']=datetime.now(timezone.utc).isoformat();out['status']='complete';io.put(KEY,out)
 print('Read-only Guangzhou evidence complete')
if __name__=='__main__':main()
