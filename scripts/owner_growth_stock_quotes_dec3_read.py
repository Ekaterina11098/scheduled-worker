"""Read all seller warehouses and exact bid quotes; no writes to WB."""
import os,requests,json
from datetime import datetime,timezone
os.environ['CHINA_TELEGRAM_BOT_TOKEN']='disabled-no-send'
from china_advertising_state import AdvertisingIO
io=AdvertisingIO();K='china_agent:owner_growth_stock_quotes:2026-12-03:v1'
def main():
 if io.get(K):return
 if not io.create(K,dict(status='reading',wb_writes=0,telegram_calls=0)):return
 out=dict(errors={},wb_writes=0,telegram_calls=0)
 try:
  r=requests.get('https://marketplace-api.wildberries.ru/api/v3/warehouses',headers={'Authorization':io.token},timeout=50);r.raise_for_status();out['warehouses']=r.json()
  prior=io.get('china_agent:owner_two_campaigns:2026-12-03:v1')
  sizes=[s['sizeID']for g in prior['goods']for s in g['sizes']]
  out['stocks']={}
  for w in out['warehouses']:
   r=requests.post('https://marketplace-api.wildberries.ru/api/v3/stocks/'+str(w['id']),json={'chrtIds':sizes},headers={'Authorization':io.token},timeout=50)
   if r.ok:out['stocks'][str(w['id'])]=r.json()
   else:out['errors']['warehouse'+str(w['id'])]=r.status_code
  out['quotes']={}
  for cid,nm,zone in [(40933588,1473243906,'recommendation'),(41325622,1535337778,'search')]:
   r=requests.post('https://advert-api.wildberries.ru/api/advert/v1/bids/min',json=dict(advert_id=cid,nm_ids=[nm],payment_type='cpc',placement_types=[zone]),headers={'Authorization':io.token},timeout=50)
   out['quotes'][str(cid)+':'+str(nm)]=dict(status=r.status_code,data=r.json())
  out['status']='complete'if not out['errors']else'partial'
 except Exception as e:out['status']='partial';out['errors']['read']=type(e).__name__
 out['observed_at']=datetime.now(timezone.utc).isoformat();io.put(K,out);print(out['status'])
if __name__=='__main__':main()
