"""Read only eight fur SKUs AFTER exact Dec4 change; no seven-day extraction."""
import os,time,json,requests
from datetime import datetime,timezone,timedelta
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_bags2_four:2026-12-05:v1'
CIDS=[41055480]
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':collection'):print('Existing one-shot read; inspect result');return
 start=datetime.fromisoformat(scope['start_utc']);end=datetime.now(timezone.utc);nids=set(scope['nm_ids'])
 e=dict(status='reading',created_at=stamp(),start=start.isoformat(),end=end.isoformat(),data={},errors={},wb_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
 validate_identity(c,WB());original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and p.endswith('/telegram_api_cache')and m in('GET','POST')
  read=u.hostname=='advert-api.wildberries.ru'and m=='GET'and p in('/api/advert/v2/adverts','/api/advert/v4/fullstats','/api/advert/v1/config')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and p=='/api/v3/orders'or m=='POST'and p=='/api/v3/stocks/2126188')
  read=read or u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and m=='POST'and p in('/api/advert/v1/bids/min','/api/advert/v2/budget')
  assert private or read,'Read-only exact postchange scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if attempt<2:time.sleep(5);continue
    raise ValueError('Read transport unavailable')from None
   if r.status_code==429 and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def stage(name,fn):
  try:e['data'][name]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:e['errors'][name]=str(ex)[:180]or type(ex).__name__
  c.put(ROOT+':collection',e)
 def orders(begin,finish):
  rows={};cursor=0
  for page in range(12):
   raw=api('marketplace-api.wildberries.ru','/api/v3/orders',params=dict(limit=1000,next=cursor,dateFrom=int(begin.timestamp()),dateTo=int(finish.timestamp())))
   part=raw.get('orders');assert isinstance(part,list)
   for r in part:
    at=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00'))
    if r['nmId']in nids and begin<=at<finish:rows[r['id']]={k:r.get(k)for k in('id','nmId','article','createdAt','convertedPrice','convertedCurrencyCode','isZeroOrder')}
   nxt=raw.get('next')
   if not part or not nxt:return dict(rows=list(rows.values()),start=begin.isoformat(),end=finish.isoformat(),coverage_complete=True,basis='FBS created units all statuses; buyer-discounted native CNY, not buyouts')
   assert nxt!=cursor;cursor=nxt
  raise ValueError('Order pagination incomplete')
 def prices():
  out=[]
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];out.extend(g for g in rows if g['nmID']in nids)
   if len(rows)<1000:break
  assert {g['nmID']for g in out}==nids;return out
 try:
  stage('config',lambda:api('advert-api.wildberries.ru','/api/advert/v1/config'))
  stage('budget',lambda:api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':CIDS}))
  stage('minima',lambda:api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',{'advert_id':41055480,'nm_ids':sorted(nids),'payment_type':'cpc','placement_types':['recommendation']}))
  stage('campaigns',lambda:api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,CIDS))}))
  stage('advertising',lambda:api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':','.join(map(str,CIDS)),'beginDate':'2026-12-01','endDate':'2026-12-05'}))
  stage('prices',prices)
  chars=sorted({s['sizeID']for g in e['data']['prices']['data']for s in g['sizes']})
  stage('stock_msk',lambda:api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':chars}))
  stage('msk',lambda:read_stock([g['vendorCode']for g in e['data']['prices']['data']],'msk'))
  def economics():
   own=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs')
   prs=dict(rows=[dict(nm_id=g['nmID'],article=g['vendorCode'],seller_price=g['sizes'][0]['discountedPrice'])for g in e['data']['prices']['data']],observed_at=stamp())
   result=model_rows(dict(products=own['own'],prices=prs,stock=e['data']['msk']['data'],fx=own['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
   result['own']={str(p['nm_id']):p for p in own['own']['rows']if p['nm_id']in nids};return result
  stage('economics',economics)
  e.update(status='complete'if not e['errors']else'partial',observed_at=stamp());c.put(ROOT+':collection',e);print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
