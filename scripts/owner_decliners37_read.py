"""Read-only final37 diagnosis: prices, stocks, funnel and ad state. No marketplace mutations."""
import json,os,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_decliners37:2026-12-01:v1'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();request=c.get(ROOT+':request');assert request['readonly'] and request['owner_id']==5122667182 and len(request['scope'])==37
 scope=request['scope'];ids={r['nm_id']for r in scope};arts=[r['article']for r in scope]
 prior=c.get(ROOT+':collection')
 if prior and prior['status']=='complete':print('Already complete; no repeated reads');return
 validate_identity(c,WB())
 e=prior or dict(status='reading',started_at=stamp(),data={},errors={},wb_writes=0,moysklad_writes=0,telegram_calls=0)
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  wb=(u.hostname=='advert-api.wildberries.ru'and m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v3/fullstats'))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/')))or(u.hostname=='seller-analytics-api.wildberries.ru'and m=='POST'and u.path=='/api/analytics/v3/sales-funnel/products')
  assert private or ms or wb,'Read-only scope';return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 if not prior:assert c.create(ROOT+':collection',e)
 def stage(k,fn):
  if k in e['data']:return
  try:e['data'][k]=fn();e['errors'].pop(k,None)
  except Exception as ex:e['errors'][k]=str(ex)[:220]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  time.sleep(1);r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 def prices():
  rows=[]
  for off in range(0,4000,1000):
   part=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params=dict(limit=1000,offset=off))['data']['listGoods'];rows.extend(z for z in part if z['nmID']in ids)
   if len(part)<1000:break
  assert {z['nmID']for z in rows}==ids;return dict(observed_at=stamp(),rows=rows)
 stage('prices',prices)
 stage('warehouses',lambda:dict(observed_at=stamp(),rows=api('marketplace-api.wildberries.ru','/api/v3/warehouses')))
 def published():
  chars=sorted({s['sizeID']for z in e['data']['prices']['rows']for s in z['sizes']});out=[]
  for w in e['data']['warehouses']['rows']:
   if w.get('isDeleting'):continue
   out.append(dict(warehouse_id=w['id'],observed_at=stamp(),**api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),'POST',body={'chrtIds':chars})))
  return out
 stage('published',published)
 class Adapter:
  def get(self,k):return c.get(k)
  def save(self,k,v):return c.put(k,v)
  def db(self,m,t,params=None,body=None,prefer=None):
   assert t=='telegram_api_cache';return c.req(m,params,body,prefer)
 def funnel():
  selected=dict(start='2026-12-01',end='2026-12-01');past=dict(start='2026-11-24',end='2026-11-24')
  body=dict(selectedPeriod=selected,pastPeriod=past,nmIds=sorted(ids),brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy=dict(field='openCard',mode='desc'),limit=1000,offset=0)
  rr=Reports(Adapter()).request(FUNNEL,body)
  if not rr['available']:raise ValueError('Funnel '+str(rr.get('status'))+' retry '+str(rr.get('retry_at')))
  raw=rr['data']['data'];assert raw['currency']=='CNY';rows=normalize_funnel(raw['products'],selected,past,ROOT+':funnel')
  c.put(ROOT+':funnel_raw',dict(request=body,response=rr))
  return dict(observed_at=rr['observed_at'],rows=rows,missing_ids=sorted(ids-{z['nm_id']for z in rows}),warning='Today partial with2hourlag; past24Nov full day, not sameclock.')
 stage('funnel',funnel)
 stage('catalogue',lambda:dict(observed_at=stamp(),**api('advert-api.wildberries.ru','/adv/v1/promotion/count')))
 def campaigns():
  wanted=sorted({n['advertId']for g in e['data']['catalogue']['adverts']if g['status']in(9,11)for n in g['advert_list']});rows=[]
  for i in range(0,len(wanted),50):rows+=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,wanted[i:i+50]))})['adverts']
  assert {z['id']for z in rows}==set(wanted);return dict(observed_at=stamp(),adverts=rows)
 stage('campaigns',campaigns)
 def stats():
  known=request['historical_campaign_ids'];wanted=sorted(set(known)|{z['id']for z in e['data']['campaigns']['adverts']});rows=[]
  for i in range(0,len(wanted),50):rows+=api('advert-api.wildberries.ru','/adv/v3/fullstats',params=dict(ids=','.join(map(str,wanted[i:i+50])),beginDate='2026-12-01',endDate='2026-12-01'))
  # Retain entire returned historical spend; scope restriction only in downstream presentation.
  return dict(observed_at=stamp(),requested_ids=wanted,rows=rows)
 stage('today_ads',stats)
 for role in('msk','guangzhou'):
  for i in range(0,len(arts),19):stage('stock_'+role+'_'+str(i),lambda role=role,i=i:read_stock(arts[i:i+19],role))
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0,moysklad_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
