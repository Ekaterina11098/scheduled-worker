"""Read exact Guangzhou warehouse evidence; no marketplace writes or messages."""
import requests,time
from datetime import datetime,timezone
from china_price_apply import IO
from china_moysklad_read import Reader
from moysklad_warehouses import select_store
KEY='china_agent:owner_guangzhou_nosales:20261203:v1'
def main():
 io=IO();ms=Reader();out={'status':'reading','wb_writes':0,'moysklad_writes':0,'telegram_calls':0}
 if io.get(KEY):return
 assert io.create(KEY,out)
 store=select_store(ms.pages('/entity/store',{}),'guangzhou');href=store['meta']['href']
 out['ms_store']={k:store.get(k) for k in ('id','name')}
 rows=ms.pages('/report/stock/all',{'filter':'store='+href+';stockMode=all;quantityMode=all'})
 out['stock']=[{k:r.get(k) for k in ('article','code','name','stock','reserve','quantity','price')} for r in rows if float(r.get('stock') or 0)>0];io.put(KEY,out)
 cards=io.db('analytics_snapshots?cabinet=eq.token_3&source=eq.cards&status=eq.complete&select=payload,collected_at&order=collected_at.desc&limit=1')
 assert len(cards)==1 and isinstance(cards[0]['payload'],list)
 out['cards_observed_at']=cards[0]['collected_at'];out['cards']=[{k:c.get(k) for k in ('nmID','vendorCode','subjectID','dimensions','sizes')} for c in cards[0]['payload']]
 def wb(path,method='GET',body=None):
  time.sleep(.8);r=requests.request(method,'https://marketplace-api.wildberries.ru'+path,headers={'Authorization':io.token},json=body,timeout=40)
  if not r.ok:raise RuntimeError('WB warehouse read HTTP '+str(r.status_code))
  return r.json()
 warehouses=wb('/api/v3/warehouses');matched=[w for w in warehouses if w['id']==2373413];assert len(matched)==1
 out['wb_store']=matched[0]
 skus=list(dict.fromkeys(sku for c in out['cards'] for z in c.get('sizes',[]) for sku in z.get('skus',[])))
 out['wb_stock']=[]
 for i in range(0,len(skus),1000):out['wb_stock']+=wb('/api/v3/stocks/2373413','POST',{'skus':skus[i:i+1000]})['stocks']
 prices=[]
 for offset in range(0,20000,1000):
  p=io.wb('/api/v2/list/goods/filter?limit=1000&offset='+str(offset))['listGoods'];prices+=p
  if len(p)<1000:break
 out['prices']=prices;out['observed_at']=datetime.now(timezone.utc).isoformat();out['status']='complete';io.put(KEY,out)
 print('Read-only Guangzhou evidence complete')
if __name__=='__main__':main()
