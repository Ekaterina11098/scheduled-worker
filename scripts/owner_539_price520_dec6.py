"""Exact539 replacement card price only1040base50discount520seller; no bids/funding/TG."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_539_price520:2026-12-06:v1'
NM=2433536624
ART='539-AdaBag-coffee'
BODY={'data':[{'nmID':NM,'price':1040,'discount':50}]}
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized']is True and a['telegram_forbidden']is True and a['nm_id']==NM and a['target_cny']==520 and a['discount']==50 and a['base_cny']==1040
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution: do not replay price upload');return
 e=dict(status='preflight',created_at=stamp(),price_writes=0,advertising_writes=0,funding_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and p in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count')or m=='POST'and p=='/api/advert/v2/budget')
  read=read or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2126188'
  write=permit and u.hostname=='discounts-prices-api.wildberries.ru'and m=='POST'and p=='/api/v2/upload/task'and kw.get('json')==BODY
  assert private or ms or read or write,'Transport outside539price'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if permit or attempt==2:raise ValueError('WB unavailable; do not replay price task')from None
    time.sleep(3);continue
   if r.status_code==429 and not permit and attempt<2:time.sleep(min(max(int(r.headers.get('X-Ratelimit-Retry',30)),15),60));continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   j=r.json()if r.content else None
   if host=='discounts-prices-api.wildberries.ru':assert not j.get('error'),str(j.get('errorText','Price API rejected'))[:150]
   return j
 def prices():
  rows=[]
  for off in range(0,5000,1000):
   j=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off});p=j['data']['listGoods'];rows+=p
   if len(p)<1000:break
  else:raise ValueError('Incomplete catalogue')
  assert all(r['currencyIsoCode4217']=='CNY'for r in rows);return {str(r['nmID']):r for r in rows}
 def exact(p):
  return p['discount']==50 and all(s['price']==1040 and s['discountedPrice']==520 for s in p['sizes'])
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def save():c.put(ROOT+':execution',e)
 try:
  validate_identity(c,WB());pr=prices();p=pr[str(NM)]
  assert p['nmID']==NM and p['vendorCode']==ART and p['currencyIsoCode4217']=='CNY'and p['editableSizePrice']is False and p['sizes']
  already=exact(p)
  assert already or p['discount']==50 and all(s['price']==1074 and s['discountedPrice']==537 for s in p['sizes']),'Unexpected current price: do not overwrite'
  assert 520>=537*.95
  native=read_stock([ART],'msk');assert native['coverage_complete']and native['cost_currency']=='CNY'
  st=native['rows'][0];assert st['price']>0 and st['stock']-st['reserve']>0
  pub=api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':[s['sizeID']for s in p['sizes']]})
  assert sum(r['amount']for r in pub['stocks'])>0
  cost=st['price']/100
  model={str(q):dict(profit_per_created_order=q*(520*.72-cost)-23-520*.05,profit_per_buyout=(q*(520*.72-cost)-23-520*.05)/q)for q in(.5,.4)}
  assert all(v['profit_per_created_order']>0 for v in model.values())
  inv=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']})
  cs=states(ids);bb=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':ids})
  e.update(before=p,all_prices_before=pr,campaigns_before=cs,budgets_before=bb,native_stock=native,published_stock=pub,models=model,already_done=already,preflight_completed_at=stamp());save()
  assert prices()==pr,'Concurrent price change'
  if not already:
   authority();key=ROOT+':step:price';j=dict(status='submitting',request=BODY,submitted_at=stamp());assert c.create(key,j)
   e.update(status='submitting',price_writes=1,price_step=key);save();permit=True
   try:
    result=api('discounts-prices-api.wildberries.ru','/api/v2/upload/task','POST',BODY);j.update(status='accepted',response=result,upload_id=result['data']['id']);c.put(key,j);e.update(status='accepted',upload_id=result['data']['id']);save()
   except Exception as ex:
    j.update(status='uncertain',reason=type(ex).__name__);c.put(key,j);raise
   finally:permit=False
  for i in range(16):
   if i:time.sleep(5)
   pa=prices()
   if exact(pa[str(NM)]):break
  assert exact(pa[str(NM)]),'Price pending: no new upload'
  target_after=pa[str(NM)]
  before_check=copy.deepcopy(pr);after_check=copy.deepcopy(pa);before_check.pop(str(NM));after_check.pop(str(NM));assert before_check==after_check,'Other seller prices changed'
  b=copy.deepcopy(p);af=copy.deepcopy(target_after);b.pop('sizes');af.pop('sizes');assert b==af,'Other539settings changed'
  assert {k:projection(v)for k,v in states(ids).items()}=={k:projection(v)for k,v in cs.items()}
  if not already:j.update(status='verified',after=target_after,verified_at=stamp());c.put(key,j)
  e.update(status='verified',after=target_after,all_other_prices_unchanged=True,advertising_unchanged=True,budgets_after=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':ids}),verified_at=stamp());save()
  print(json.dumps({k:e[k]for k in('status','already_done','price_writes','funding_writes','advertising_writes','telegram_calls')}))
 except Exception as ex:
  e.update(status='needs_readback'if e['price_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
