"""Bounded read-only current prices, both stores and both published stock routes. No marketplace mutations."""
import os,json,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_decliners_calc:2026-12-01:v1'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();request=c.get(ROOT+':request')or{}
 assert request.get('readonly') is True and request.get('owner_id')==5122667182 and len(request['scope'])==23
 prior=c.get(ROOT+':collection')
 if prior and prior.get('status')=='complete':print('Already collected; no repeated reads');return
 validate_identity(c,WB())
 scope=request['scope'];ids={r['nm_id']for r in scope};arts=[r['article']for r in scope];campaigns=request['campaign_ids']
 original=requests.sessions.Session.request
 def guard(session,method,url,**kw):
  u=urlparse(url);m=method.upper();body=kw.get('json')or{}
  private=url.startswith(c.url)and u.path.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in ['/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all']
  wb=(m=='GET'and((u.hostname=='discounts-prices-api.wildberries.ru'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='advert-api.wildberries.ru'and u.path=='/api/advert/v2/adverts')))or(m=='POST'and u.hostname=='marketplace-api.wildberries.ru'and u.path in('/api/v3/stocks/2126188','/api/v3/stocks/2373413'))
  assert private or ms or wb,'Read-only collection endpoint guard'
  return original(session,method,url,**kw)
 requests.sessions.Session.request=guard
 e=prior or dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,moysklad_writes=0,telegram_calls=0)
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 if not prior:assert c.create(ROOT+':collection',e)
 def stage(name,fn):
  if name in e['data']:return
  try:e['data'][name]=fn();e['errors'].pop(name,None)
  except Exception as ex:e['errors'][name]=str(ex)[:250]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache'},timeout=(10,50))
  if not r.ok:raise ValueError('WB read HTTP '+str(r.status_code))
  return r.json()
 def prices():
  rows=[];offset=0
  for _ in range(10):
   page=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':offset})['data']['listGoods'];rows.extend(g for g in page if g['nmID']in ids)
   if len(page)<1000:break
   offset+=1000
  else:raise ValueError('Price coverage')
  assert {r['nmID']for r in rows}==ids
  return dict(observed_at=stamp(),rows=rows)
 def published(warehouse):
  assert 'prices'in e['data']
  chars=sorted({s['sizeID']for r in e['data']['prices']['rows']for s in r['sizes']})
  return dict(observed_at=stamp(),warehouse_id=warehouse,**api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(warehouse),'POST',body={'chrtIds':chars}))
 stage('prices',prices)
 stage('campaigns',lambda:dict(observed_at=stamp(),**api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,campaigns))})))
 stage('stock_msk',lambda:read_stock(arts,'msk'))
 stage('stock_gua',lambda:read_stock(arts,'guangzhou'))
 stage('published_msk',lambda:published(2126188))
 stage('published_gua',lambda:published(2373413))
 e.update(status='complete'if not e['errors']and len(e['data'])==6 else'partial',completed_at=stamp());save()
 print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0,moysklad_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
