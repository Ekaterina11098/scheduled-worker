"""Bounded owner-requested reads only. No marketplace mutations or Telegram."""
import requests,os,json
from datetime import datetime,timezone
from china_advertising_state import AdvertisingIO
from china_moysklad_read import read_stock
K='china_agent:owner_two_campaigns:2026-12-03:v1'
os.environ['CHINA_TELEGRAM_BOT_TOKEN']='disabled-no-send'
io=AdvertisingIO()
def now():return datetime.now(timezone.utc).isoformat()
def main():
 if io.get(K):print('Existing read preserved');return
 if not io.create(K,dict(status='reading',started_at=now(),wb_writes=0,telegram_calls=0)):return
 out=dict(status='reading',errors={},wb_writes=0,telegram_calls=0)
 try:
  r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':'42068228,42088552'},headers={'Authorization':io.token},timeout=50);r.raise_for_status()
  out['campaigns']=r.json()['adverts']
  ids={n['nm_id']for c in out['campaigns']for n in c['nm_settings']}
  r=requests.get('https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',params={'limit':1000,'offset':0},headers={'Authorization':io.token},timeout=50);r.raise_for_status()
  goods=r.json()['data']['listGoods']
  if len(goods)>=1000:raise ValueError('Incomplete prices')
  out['goods']=[g for g in goods if g['nmID']in ids]
  arts=[g['vendorCode']for g in out['goods']]
  for role in ['msk','guangzhou']:
   try:out[role]=read_stock(arts,warehouse_role=role)
   except Exception as e:out['errors'][role]=str(e)
  sizes=[s['sizeID']for g in out['goods']for s in g['sizes']]
  r=requests.post('https://marketplace-api.wildberries.ru/api/v3/stocks/2126188',json={'chrtIds':sizes},headers={'Authorization':io.token},timeout=50);r.raise_for_status();out['published']=r.json()
  out['status']='complete'if not out['errors']else'partial'
 except Exception as e:out['errors']['read']=type(e).__name__+':'+str(e);out['status']='partial'
 out['observed_at']=now();io.put(K,out);print(json.dumps({'status':out['status'],'errors':out['errors']}))
if __name__=='__main__':main()
