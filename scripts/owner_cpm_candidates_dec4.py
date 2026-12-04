"""Read-only CPM feasibility and typed seven-day candidate inputs. Never creates ads."""
import copy,json,os,re,time,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_cpm_candidates:2026-12-04:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope['owner_id']==5122667182 and scope['read_only']and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':result'):print('Existing one-shot read; no replay');return
 e=dict(status='reading',created_at=stamp(),wb_writes=0,telegram_calls=0,errors={});assert c.create(ROOT+':result',e)
 def save():c.put(ROOT+':result',copy.deepcopy(e))
 validate_identity(c,WB());original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and p.endswith('/telegram_api_cache'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/api/advert/v4/fullstats','/api/advert/v1/config','/adv/v1/promotion/count')or m=='POST'and p=='/api/advert/v1/bids/min')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  assert private or read,'Read-only CPM analysis';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None,optional=False):
  time.sleep(1);r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
  if optional and not r.ok:return dict(http_status=r.status_code,response_excerpt=r.text[:1000])
  assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 try:
  count=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({n['advertId']for g in count['adverts']if g['status']in(9,11)for n in g['advert_list']});assert len(ids)<=50
  e['campaigns']=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts'];e['campaigns_observed_at']=stamp();e['config']=api('advert-api.wildberries.ru','/api/advert/v1/config');save()
  stats=api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':','.join(map(str,ids)),'beginDate':'2026-11-27','endDate':'2026-12-03'});assert isinstance(stats.get('rows'),list)and all(r['currency']=='CNY'for r in stats['rows']);e['statistics']=stats;e['statistics_observed_at']=stamp();save()
  old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');subjects=old['subjects']['by_nm'];goods={}
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods']
   goods.update({g['nmID']:g for g in rows if re.search(r'(NoelBag|AngelaBag)',g['vendorCode'],re.I)and subjects.get(str(g['nmID']))==50})
   if len(rows)<1000:break
  prs=[]
  for nm,g in goods.items():
   values={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(values)==1
   prs.append(dict(nm_id=nm,article=g['vendorCode'],seller_price=next(iter(values)),size_ids=[s['sizeID']for s in g['sizes']]))
  pr=dict(rows=prs,observed_at=stamp());mapping={s:p['nm_id']for p in prs for s in p['size_ids']};pub={}
  for wh in (2126188,2373413):
   raw=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':sorted(mapping)});pub[str(wh)]=dict(raw=raw,observed_at=stamp())
  st=read_stock([p['article']for p in prs],'msk');assert st['coverage_complete']and st['cost_currency']=='CNY'
  models=model_rows(dict(products=old['own'],prices=pr,stock=st,fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  e.update(prices=pr,published=pub,stock=st,economics=models);save()
  # Quote only; a CPC campaign may reject a CPM quotation. Never create a draft to bypass this.
  quoteids=[n for n in (1473243894,1473243901,1473244345)if n in goods]
  e['cpm_minimum_probe']=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',dict(advert_id=41298169,nm_ids=quoteids,payment_type='cpm',placement_types=['search']),optional=True)
  e.update(status='complete',observed_at=stamp(),begin_date='2026-11-27',end_date='2026-12-03',selling_routes_changed=False);save()
  print(json.dumps(dict(status=e['status'],campaigns=len(e['campaigns']),typed_rows=len(stats['rows']),candidate_inputs=len(prs),wb_writes=0)))
 except Exception as ex:e.update(status='partial'if e.get('statistics')else'failed',reason=str(ex)[:250]or type(ex).__name__,completed_at=stamp());save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()