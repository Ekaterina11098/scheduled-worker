"""Read public buyer prices for all China fur seller identities, no marketplace writes."""
import requests,time
from datetime import datetime,timezone
from china_price_apply import IO
KEY='china_agent:owner_fur_all_spp:20261205:v1'
def main():
 io=IO()
 if io.get(KEY):return
 out=dict(status='reading',wb_writes=0,telegram_calls=0,errors={});assert io.create(KEY,out)
 prices=[]
 for offset in range(0,20000,1000):
  rows=io.wb('/api/v2/list/goods/filter?limit=1000&offset='+str(offset))['listGoods'];prices+=rows
  if len(rows)<1000:break
 out['seller']=[p for p in prices if 'fur' in p.get('vendorCode','').lower()];assert len(out['seller'])>=25
 io.put(KEY,out)
 for curr in ('rub','cny'):
  for version in (4,2):
   try:
    time.sleep(1)
    r=requests.get('https://card.wb.ru/cards/v'+str(version)+'/detail',params=dict(appType=1,curr=curr,dest=-1257786,spp=30,nm=';'.join(str(p['nmID']) for p in out['seller']),_owner_read=time.time_ns()),headers={'User-Agent':'Mozilla/5.0','Cache-Control':'no-cache'},timeout=(10,40))
    assert r.ok,'Public HTTP '+str(r.status_code)
    j=r.json();rows=j.get('products',j.get('data',{}).get('products'));assert isinstance(rows,list) and rows,'No public products'
    out['public_'+curr]=rows;break
   except Exception as ex:out['errors'][curr+'_v'+str(version)]=str(ex) if isinstance(ex,AssertionError) else type(ex).__name__
 out['observed_at']=datetime.now(timezone.utc).isoformat();out['status']='complete';io.put(KEY,out)
 print('Fur buyer price read complete')
if __name__=='__main__':main()
