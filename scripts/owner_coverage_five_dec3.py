"""Bounded China coverage diagnostics: marketplace read-only, no messages."""
import json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_coverage_five:2026-12-03:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request')
 assert scope and scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if(c.get(ROOT+':result')or{}).get('completed_at'):print('Existing completed diagnostic; no repeated reads');return
 e=dict(status='reading',started_at=stamp(),wb_writes=0,telegram_calls=0,moysklad_writes=0,errors={})
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  wb=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats')or m=='POST'and u.path in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='content-api.wildberries.ru'and m=='POST'and u.path in('/content/v2/get/cards/list','/content/v2/get/cards/trash')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/'))or u.hostname=='seller-analytics-api.wildberries.ru'and(m=='POST'and url==FUNNEL or m=='GET'and u.path=='/api/v1/analytics/banned-products/blocked'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'
  public=u.hostname=='card.wb.ru'and m=='GET'and u.path=='/cards/v4/detail'and not kw.get('headers',{}).get('Authorization')
  assert private or wb or ms or public,'Read-only diagnostic endpoint guard'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':result',e)
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(.65);r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55),allow_redirects=False)
  assert r.ok,path+' HTTP '+str(r.status_code)
  return r.json()if r.content else None
 class Adapter:
  def get(self,key):return c.get(key)
  def save(self,key,value):return c.put(key,value)
  def db(self,method,table,params=None,body=None,prefer=None):
   assert table=='telegram_api_cache';return c.req(method,params,body,prefer)
 try:
  save();validate_identity(c,WB());e['config']=api('advert-api.wildberries.ru','/api/advert/v1/config');assert e['config']['currency']=='CNY'
  wanted={x['nm']for x in scope['items']};e['prices']=[]
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];e['prices'] +=[x for x in rows if x['nmID']in wanted]
   if len(rows)<1000:break
  assert {x['nmID']for x in e['prices']}==wanted and all(x['currencyIsoCode4217']=='CNY'for x in e['prices'])
  e['cards']={}
  for spec in scope['items']:
   raw=api('content-api.wildberries.ru','/content/v2/get/cards/list','POST',{'settings':{'sort':{'ascending':False},'cursor':{'limit':100},'filter':{'withPhoto':-1,'textSearch':str(spec['nm'])}}})
   e['cards'][str(spec['nm'])]={'response':raw,'exact':[x for x in raw.get('cards',[])if x['nmID']==spec['nm']]}
  e['warehouses']=api('marketplace-api.wildberries.ru','/api/v3/warehouses');e['stocks']={}
  chars=[s['sizeID']for g in e['prices']for s in g['sizes']]
  single=next(s['sizeID']for g in e['prices']if g['nmID']==scope['items'][-1]['nm']for s in g['sizes'])
  for wh in e['warehouses']:
   rows=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh['id']),'POST',{'chrtIds':chars})['stocks'];e['stocks'][str(wh['id'])]={'rows':rows,'missing_size_ids':sorted(set(chars)-{x['chrtId']for x in rows})}
   e['stocks'][str(wh['id'])]['single_last_item']=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh['id']),'POST',{'chrtIds':[single]})
  e['stock_observed_at']=stamp();save()
  for role in('msk','guangzhou'):
   try:e[role]=read_stock([x['article']for x in scope['items']],role)
   except Exception as ex:e['errors']['ms:'+role]=str(ex)[:180]
  try:e['blocked']=dict(status='complete',response=api('seller-analytics-api.wildberries.ru','/api/v1/analytics/banned-products/blocked',params={'sort':'nmId','order':'asc'}),observed_at=stamp())
  except Exception as ex:e['blocked']=dict(status='unavailable',reason=str(ex)[:180])
  count=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({v['advertId']for a in count['adverts']for v in a['advert_list']});allc=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts']
  e['all_campaigns']=allc;e['campaigns']=[x for x in allc if any(n['nm_id']in wanted for n in x['nm_settings'])]
  active=[x['id']for x in e['campaigns']if x['status']in(9,11)]
  e['budgets']=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':active})
  today=datetime.now(timezone.utc).astimezone(__import__('zoneinfo').ZoneInfo('Europe/Moscow')).date().isoformat()
  e['advertising']=api('advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':','.join(map(str,active)),'beginDate':today,'endDate':today});e['advertising_observed_at']=stamp();save()
  body=dict(selectedPeriod={'start':today,'end':today},pastPeriod={'start':'2026-12-02','end':'2026-12-02'},nmIds=sorted(wanted),brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy={'field':'openCard','mode':'desc'},limit=10,offset=0)
  rr=Reports(Adapter()).request(FUNNEL,body);e['funnel']=dict(request=body,response=rr)
  if rr['available']:
   raw=rr['data']['data'];assert raw['currency']=='CNY';e['funnel']['normalized']=normalize_funnel(raw['products'],body['selectedPeriod'],body['pastPeriod'],ROOT+':result')
  e['public_probe']={}
  try:
   rr=requests.get('https://card.wb.ru/cards/v4/detail',params={'appType':1,'curr':'rub','dest':-1257786,'spp':30,'nm':';'.join(map(str,sorted(wanted)))},timeout=(10,35),allow_redirects=False)
   e['public_probe']={'status_code':rr.status_code,'destination':-1257786,'currency':'RUB','observed_at':stamp()}
   if rr.ok:e['public_probe']['response']=rr.json()
  except Exception as ex:e['public_probe']['error']=type(ex).__name__
  e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],error_keys=list(e['errors']),wb_writes=0,telegram_calls=0)))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:220],completed_at=stamp());save();raise
if __name__=='__main__':main()
