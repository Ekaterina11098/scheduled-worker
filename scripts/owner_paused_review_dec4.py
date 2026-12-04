"""Read one newly launched search campaign only; no business writes."""
import os,time,json,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_paused_review:2026-12-04:v1'
CIDS=[42499736,42404474,42088552,41332083]
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':collection'):print('Existing one-shot read; inspect result');return
 e=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
 validate_identity(c,WB());original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and p.endswith('/telegram_api_cache')and m in('GET','POST')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/api/advert/v4/fullstats','/adv/v1/promotion/count')or m=='POST'and p=='/api/advert/v2/budget'and kw.get('json')=={'advertIds':CIDS})or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  assert private or read,'Read-only scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(3):
   r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   if r.status_code==429 and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def stage(name,fn):
  try:e['data'][name]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:e['errors'][name]=str(ex)[:180]or type(ex).__name__
  c.put(ROOT+':collection',e)
 try:
  stage('listing',lambda:api('advert-api.wildberries.ru','/adv/v1/promotion/count'))
  ids=sorted({n['advertId']for g in e['data']['listing']['data']['adverts']if g['status']in(9,11)for n in g['advert_list']}|set(CIDS))
  assert len(ids)<=50
  stage('campaigns',lambda:api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))}))
  cps=e['data']['campaigns']['data']['adverts'];assert set(CIDS)<={cp['id']for cp in cps}
  wanted={n['nm_id']for cp in cps if cp['id']in CIDS for n in cp['nm_settings']}
  assert 0<len(wanted)<=150
  stage('budgets',lambda:api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':[CID]}))
  stage('advertising',lambda:api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':','.join(map(str,CIDS)),'beginDate':'2026-12-01','endDate':'2026-12-04'}))
  def prices():
   out=[]
   for off in range(0,10000,1000):
    rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];out.extend(g for g in rows if g['nmID']in wanted)
    if len(rows)<1000:break
   assert {g['nmID']for g in out}==wanted;return out
  stage('prices',prices)
  chars=sorted({s['sizeID']for g in e['data']['prices']['data']for s in g['sizes']})
  stage('stock_msk',lambda:api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':chars}))
  stage('stock_gua',lambda:api('marketplace-api.wildberries.ru','/api/v3/stocks/2373413','POST',{'chrtIds':chars}))
  e.update(status='complete'if not e['errors']else'partial',observed_at=stamp());c.put(ROOT+':collection',e);print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
