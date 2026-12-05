"""Five expensive China bags: read-only diagnosis; no business writes or Telegram."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_expensive5:2026-12-05:v1'
IDS={1473243091,1473243453,1473243454,1473245494,1473245513}
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB());out=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0)
 def api(host,path,params=None,body=None):
  time.sleep(1)
  for n in range(2):
   r=requests.request('POST'if body is not None else'GET','https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=60)
   if r.status_code==429 and n==0:time.sleep(25);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()
 def save(k,fn):
  try:out['data'][k]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:out['errors'][k]=type(ex).__name__+': '+str(ex)[:160]
  c.put(ROOT+':collection',out)
 listing=api('advert-api.wildberries.ru','/adv/v1/promotion/count')
 cps=api('advert-api.wildberries.ru','/api/advert/v2/adverts',dict(ids=','.join(str(x['advertId'])for g in listing['adverts']if g['status']in(4,9,11)for x in g['advert_list'])))['adverts']
 out['data']['campaigns']=dict(data=cps,observed_at=stamp())
 save('v4',lambda:api('advert-api.wildberries.ru','/api/advert/v4/fullstats',dict(advertIds=','.join(str(x['id'])for x in cps),beginDate='2026-12-04',endDate='2026-12-05')))
 pp=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',dict(limit=1000,offset=0));assert not pp['error']
 goods=[g for g in pp['data']['listGoods']if g['nmID']in IDS];assert len(goods)==5
 out['data']['prices']=dict(data=goods,observed_at=stamp())
 chars=[sz['sizeID']for g in goods for sz in g['sizes']]
 for wh in(2126188,2373413):save('stock_'+str(wh),lambda wh=wh:api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),body=dict(chrtIds=chars)))
 save('msk',lambda:read_stock([g['vendorCode']for g in goods],'msk'))
 save('gua',lambda:read_stock([g['vendorCode']for g in goods],'gua'))
 cards=[]
 for nm in sorted(IDS):
  save('card_'+str(nm),lambda nm=nm:api('content-api.wildberries.ru','/content/v2/get/cards/list',body=dict(settings=dict(cursor=dict(limit=100),filter=dict(textSearch=str(nm),withPhoto=-1)))))
 class Adapter:
  def get(self,k):return c.get(k)
  def save(self,k,v):return c.put(k,v)
  def db(self,method,table,params=None,body=None,prefer=None):
   assert table=='telegram_api_cache'
   return c.req(method,params,body,prefer)
 body=dict(selectedPeriod=dict(start='2026-12-05',end='2026-12-05'),pastPeriod=dict(start='2026-12-04',end='2026-12-04'),nmIds=sorted(IDS),brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy=dict(field='openCard',mode='desc'),limit=100,offset=0)
 def funnel():
  res=Reports(Adapter()).request(FUNNEL,body)
  assert res['available'],res.get('status','Funnel unavailable')
  assert res['data']['data']['currency']=='CNY'
  rows=res['data']['data']['products']
  return dict(rows=normalize_funnel(rows,body['selectedPeriod'],body['pastPeriod'],ROOT+':funnel_raw'),raw=res,request=body,complete=len(rows)<100)
 save('funnel',funnel)
 mins={}
 for cp in cps:
  nms=[r['nm_id']for r in cp['nm_settings']if r['nm_id']in IDS]
  if cp['status']!=9 or not nms:continue
  typ='search'if cp['settings']['placements']['search']else'recommendation'
  save('min_'+str(cp['id']),lambda cp=cp,nms=nms,typ=typ:api('advert-api.wildberries.ru','/api/advert/v1/bids/min',body=dict(advert_id=cp['id'],nm_ids=nms,payment_type='cpc',placement_types=[typ])))
  save('budget_'+str(cp['id']),lambda cp=cp:api('advert-api.wildberries.ru','/adv/v1/budget',dict(id=cp['id'])))
  time.sleep(13)
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp());c.put(ROOT+':collection',out)
 print(json.dumps(dict(status=out['status'],errors=out['errors'],wb_writes=0)))
if __name__=='__main__':main()
