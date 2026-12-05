"""Read-only whole China growth refresh. No marketplace mutations or Telegram."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_rollback_review:2026-12-05:v1'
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
 listing=get('advert-api.wildberries.ru','/adv/v1/promotion/count')
 ids=sorted({x['advertId']for g in listing['adverts']if g['status']in(4,9,11)for x in g['advert_list']})
 save('campaigns',lambda:get('advert-api.wildberries.ru','/api/advert/v2/adverts',dict(ids=','.join(map(str,ids)))))
 save('v4',lambda:get('advert-api.wildberries.ru','/api/advert/v4/fullstats',dict(advertIds=','.join(map(str,ids)),beginDate='2026-12-02',endDate='2026-12-05')))
 save('prices',lambda:get('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',dict(limit=1000,offset=0)))
 if 'prices'in out['data']:
  pp=out['data']['prices']['data'];assert not pp.get('error')
  rows=pp['data']['listGoods'];assert len(rows)<1000
  chars=[s['sizeID']for g in rows for s in g['sizes']]
  save('stocks',lambda:get('marketplace-api.wildberries.ru','/api/v3/stocks/2126188',body=dict(chrtIds=chars)))
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp())
 assert c.create(ROOT+':collection',out)
 print(json.dumps(dict(status=out['status'],errors=out['errors'])))
if __name__=='__main__':main()
