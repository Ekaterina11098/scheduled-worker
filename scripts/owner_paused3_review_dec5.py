"""Read-only paused three campaign article review; no marketplace mutations."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_paused3_review:2026-12-05:v1'
TARGET=[41332083,42088552,42404474]
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB());out=dict(status='reading',wb_writes=0,telegram_calls=0,data={},errors={})
 def get(host,path,params=None,body=None):
  time.sleep(.8)
  for attempt in range(2):
   r=requests.request('POST' if body is not None else 'GET','https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
   if r.status_code==429 and attempt==0:time.sleep(25);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()
 def save(k,fn):
  try:out['data'][k]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:out['errors'][k]=str(ex)[:180]
 listing=get('advert-api.wildberries.ru','/adv/v1/promotion/count')
 ids=sorted({x['advertId']for g in listing['adverts']if g['status']in(4,9,11)for x in g['advert_list']}|set(TARGET))
 save('campaigns',lambda:get('advert-api.wildberries.ru','/api/advert/v2/adverts',dict(ids=','.join(map(str,ids)))))
 save('budgets',lambda:get('advert-api.wildberries.ru','/api/advert/v2/budget',body=dict(advertIds=TARGET)))
 save('v4',lambda:get('advert-api.wildberries.ru','/api/advert/v4/fullstats',dict(advertIds=','.join(map(str,TARGET)),beginDate='2026-11-29',endDate='2026-12-05')))
 cp={x['id']:x for x in out['data']['campaigns']['data']['adverts']if x['id']in TARGET}
 wanted={n['nm_id']for x in cp.values()for n in x['nm_settings']}
 def prices():
  p=get('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',dict(limit=1000,offset=0));assert not p.get('error')
  rows=p['data']['listGoods'];assert len(rows)<1000
  result=[g for g in rows if g['nmID']in wanted];assert {g['nmID']for g in result}==wanted
  return result
 save('prices',prices)
 goods=out['data']['prices']['data'];chars=[s['sizeID']for g in goods for s in g['sizes']]
 for wh in(2126188,2373413):save('stock_'+str(wh),lambda wh=wh:get('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),body=dict(chrtIds=chars)))
 for cid in TARGET:
  typ='search' if cp[cid]['settings']['placements']['search']else'recommendation'
  save('minima_'+str(cid),lambda cid=cid,typ=typ:get('advert-api.wildberries.ru','/api/advert/v1/bids/min',body=dict(advert_id=cid,nm_ids=[n['nm_id']for n in cp[cid]['nm_settings']],payment_type='cpc',placement_types=[typ])))
  articles=[g['vendorCode']for g in goods if g['nmID']in{n['nm_id']for n in cp[cid]['nm_settings']}]
  role='msk'if cid==41332083 else'guangzhou'
  for i in range(0,len(articles),20):save('native_'+str(cid)+'_'+str(i),lambda aa=articles[i:i+20],role=role:read_stock(aa,role))
 def cards():
  allcards=[];cursor={'limit':100}
  for i in range(10):
   page=get('content-api.wildberries.ru','/content/v2/get/cards/list',body={'settings':{'cursor':cursor,'filter':{'withPhoto':-1}}})
   rows=page['cards'];allcards.extend([x for x in rows if x['nmID']in wanted])
   if page['cursor']['total']<100:break
   cursor={'limit':100,'updatedAt':page['cursor']['updatedAt'],'nmID':page['cursor']['nmID']}
  else:raise ValueError('Cards pagination incomplete')
  assert {x['nmID']for x in allcards}==wanted
  return [{k:x.get(k)for k in('nmID','vendorCode','dimensions','characteristics','sizes','title','subjectID')}for x in allcards]
 save('cards',cards)
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp())
 assert c.create(ROOT+':collection',out)
 print(json.dumps(dict(status=out['status'],errors=out['errors'])))
if __name__=='__main__':main()
