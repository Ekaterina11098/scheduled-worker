"""Read-only four SKU restart evidence. No marketplace changes."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_bags2_four_review:2026-12-05:v1'
IDS=[1473243908,1473243897,1473245499,1473245002]
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB());out=dict(status='reading',wb_writes=0,telegram_calls=0,data={},errors={})
 def get(host,path,params=None,body=None):
  for attempt in range(2):
   r=requests.request('POST' if body is not None else 'GET','https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
   if r.status_code==429 and attempt==0:time.sleep(25);continue
   assert r.ok,'HTTP '+str(r.status_code)
   return r.json()
 def save(k,fn):
  try:out['data'][k]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:out['errors'][k]=str(ex)[:160]
 save('campaign',lambda:get('advert-api.wildberries.ru','/api/advert/v2/adverts',dict(ids='41055480')))
 save('budget',lambda:get('advert-api.wildberries.ru','/api/advert/v2/budget',body=dict(advertIds=[41055480])))
 save('v4',lambda:get('advert-api.wildberries.ru','/api/advert/v4/fullstats',dict(advertIds='41055480',beginDate='2026-12-02',endDate='2026-12-05')))
 save('minima',lambda:get('advert-api.wildberries.ru','/api/advert/v1/bids/min',body=dict(advert_id=41055480,nm_ids=IDS,payment_type='cpc',placement_types=['recommendation'])))
 def prices():
  p=get('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',dict(limit=1000,offset=0))
  assert not p.get('error')
  rows=p['data']['listGoods'];assert len(rows)<1000
  return [g for g in rows if g['nmID']in IDS]
 save('prices',prices)
 if 'prices'in out['data']:
  rows=out['data']['prices']['data'];assert len(rows)==4
  chars=[s['sizeID']for g in rows for s in g['sizes']]
  save('stocks',lambda:get('marketplace-api.wildberries.ru','/api/v3/stocks/2126188',body=dict(chrtIds=chars)))
  save('native',lambda:read_stock([g['vendorCode']for g in rows],'msk'))
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp())
 assert c.create(ROOT+':collection',out)
 print(json.dumps(dict(status=out['status'],errors=out['errors'])))
if __name__=='__main__':main()
