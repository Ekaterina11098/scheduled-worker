"""Bounded owner-requested package preflight. Marketplace and Telegram are read-only."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_424_launch:2026-12-03:v1'

def main():
 c=Cache();scope=c.get(ROOT+':request')
 assert scope and scope['owner_id']==5122667182 and scope['read_only'] is True
 assert datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 previous=c.get(ROOT+':collection')
 if previous and previous.get('status')=='complete':
  print(json.dumps(dict(status='complete',existing=True,wb_writes=0,telegram_calls=0)));return
 e=dict(status='collecting',started_at=stamp(),wb_writes=0,telegram_calls=0,moysklad_writes=0,errors={})
 c.put(ROOT+':collection',e)
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/') and (m=='GET' or u.path.endswith('/telegram_api_cache') and m=='POST')
  wb=(u.hostname=='advert-api.wildberries.ru' and (m=='GET' and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats') or m=='POST' and u.path in('/api/advert/v2/budget','/api/advert/v1/bids/min')) or u.hostname=='seller-analytics-api.wildberries.ru' and m=='POST' and url==FUNNEL or u.hostname=='discounts-prices-api.wildberries.ru' and m=='GET' and u.path=='/api/v2/list/goods/filter' or u.hostname=='marketplace-api.wildberries.ru' and (m=='GET' and u.path=='/api/v3/warehouses' or m=='POST' and u.path.startswith('/api/v3/stocks/')))
  ms=u.hostname=='api.moysklad.ru' and m=='GET'
  assert private or wb or ms,'Read-only preflight endpoint denied'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 last_quote=0
 def api(host,path,method='GET',body=None,params=None):
  nonlocal last_quote
  for attempt in range(3):
   wait=13-(time.monotonic()-last_quote) if path=='/api/advert/v1/bids/min' else .7
   if wait>0:time.sleep(wait)
   if path=='/api/advert/v1/bids/min':last_quote=time.monotonic()
   r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   if r.status_code==429 and attempt<2:time.sleep(30);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json() if r.content else None
 try:
  validate_identity(c,WB())
  config=api('advert-api.wildberries.ru','/api/advert/v1/config');assert config['currency']=='CNY';e['config']=config
  count=api('advert-api.wildberries.ru','/adv/v1/promotion/count')
  ids=sorted({v['advertId']for a in count['adverts'] if a['status'] in (9,11) for v in a['advert_list']}|set(scope['campaign_ids']))
  campaigns=[]
  for start in range(0,len(ids),50):campaigns+=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']
  assert {x['id']for x in campaigns}==set(ids);e['campaigns']=campaigns;e['campaigns_observed_at']=stamp();save()
  e['budgets']=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':ids});e['budgets_observed_at']=stamp();save()
  wanted=set(scope['nm_ids']);goods=[]
  for offset in range(0,10000,1000):
   page=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':offset})['data']['listGoods']
   goods += [g for g in page if g['nmID'] in wanted]
   if len(page)<1000:break
  assert len({g['nmID']for g in goods})==len(goods)
  e['goods']=goods;e['missing_goods']=sorted(wanted-{g['nmID']for g in goods});e['goods_observed_at']=stamp();save()
  whs=api('marketplace-api.wildberries.ru','/api/v3/warehouses');assert isinstance(whs,list)
  e['warehouses']=whs;chars=sorted({z['sizeID']for g in goods for z in g['sizes']});e['stocks']={};e['stock_missing']={}
  for wh in whs:
   value=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh['id']),'POST',{'chrtIds':chars})
   assert isinstance(value['stocks'],list) and all(type(s['amount']) is int and s['amount']>=0 and s['chrtId'] in chars for s in value['stocks'])
   e['stocks'][str(wh['id'])]=value
   e['stock_missing'][str(wh['id'])]=sorted(set(chars)-{s['chrtId']for s in value['stocks']})
   save()
  e['stocks_observed_at']=stamp();save()
  articles=[g['vendorCode']for g in goods]
  for role in ('msk','guangzhou'):
   try:
    value=read_stock(articles,role);assert value['cost_currency']=='CNY';e[role]=value
   except Exception as ex:e['errors'][role]=str(ex)[:220]
   save()
  e['minimum_quotes']={}
  byid={r['id']:r for r in campaigns}
  for cid,zone in scope['quote_campaigns']:
   members=byid[cid]['nm_settings'];peers=[n['nm_id']for n in members if n['bids_kopecks'].get('search' if zone=='search' else 'recommendations',0)>0]
   assert peers
   try:e['minimum_quotes'][str(cid)]=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',{'advert_id':cid,'nm_ids':[n['nm_id']for n in members if n['nm_id']in wanted] or peers[:1],'payment_type':'cpc','placement_types':[zone]})
   except Exception as ex:e['errors']['quote:'+str(cid)]=str(ex)[:220]
   save()
  try:
   e['statistics']=api('advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':','.join(map(str,scope['campaign_ids'])),'beginDate':'2026-11-30','endDate':'2026-12-03'})
   e['statistics_observed_at']=stamp()
  except Exception as ex:e['errors']['statistics']=str(ex)[:220]

  class Adapter:
   def get(self,key):return c.get(key)
   def save(self,key,value):return c.put(key,value)
   def db(self,method,table,params=None,body=None,prefer=None):
    assert table=='telegram_api_cache';return c.req(method,params,body,prefer)
  body=dict(selectedPeriod={'start':'2026-12-03','end':'2026-12-03'},pastPeriod={'start':'2026-12-02','end':'2026-12-02'},nmIds=sorted(wanted),brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy={'field':'openCard','mode':'desc'},limit=100,offset=0)
  rr=Reports(Adapter()).request(FUNNEL,body);e['funnel']={'request':body,'response':rr}
  if rr['available']:
   data=rr['data']['data'];assert data['currency']=='CNY';e['funnel']['normalized']=normalize_funnel(data['products'],body['selectedPeriod'],body['pastPeriod'],ROOT+':collection')
  e['statistics_missing_ids']=sorted(set(scope['campaign_ids'])-{x['advertId']for x in e.get('statistics',[])})
  if e['statistics_missing_ids']:e['errors']['statistics_coverage']='Campaign missing from returned statistics, not zero'

  e.update(status='complete' if not e['errors'] and not e['missing_goods'] else 'partial',completed_at=stamp());save()
  print(json.dumps(dict(status=e['status'],campaigns=len(campaigns),goods=len(goods),warehouses=len(whs),errors=e['errors'],wb_writes=0,telegram_calls=0)))
 except Exception as ex:
  e.update(status='failed',reason=str(ex)[:300],completed_at=stamp());save();raise

if __name__=='__main__':main()

