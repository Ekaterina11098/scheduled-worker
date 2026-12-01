"""Exact owner595 inventory/reserve audit. All marketplace and MoySklad endpoints read-only."""
import json,os,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock,Reader,BASE
ART='595-Noelbag-zblack';NM=1473243890;KEY='china_agent:owner_595_reserve:2026-12-01:v1'
IDS=[6281212473,6386938235,6390780651,6392688590,6392966895,6393030201,6393605796]
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache()
 if c.get(KEY):print('Existing read-only audit; no repeated collection');return
 e=dict(status='reading',article=ART,nm_id=NM,started_at=stamp(),wb_writes=0,moysklad_writes=0,telegram_calls=0,errors={});assert c.create(KEY,e)
 original=requests.sessions.Session.request
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();b=kw.get('json')or{}
  private=url.startswith(c.url) and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru' and m=='GET' and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all','/api/remap/1.2/report/byoperations/reserve')
  wb=(u.hostname=='discounts-prices-api.wildberries.ru' and m=='GET' and u.path=='/api/v2/list/goods/filter') or (u.hostname=='marketplace-api.wildberries.ru' and ((m=='GET' and u.path=='/api/v3/orders/new')or(m=='POST' and u.path=='/api/v3/orders/status' and set(b.get('orders',[]))==set(IDS))or(m=='POST' and u.path in('/api/v3/stocks/1863255','/api/v3/stocks/854652','/api/v3/stocks/2126188'))))
  assert private or ms or wb,'Read-only scope';return original(s,method,url,*args,**kw)
 validate_identity(c,WB());requests.sessions.Session.request=guard
 def save():c.put(KEY,json.loads(json.dumps(e)))
 def stage(k,fn):
  try:e[k]=fn()
  except Exception as ex:e['errors'][k]=str(ex)[:180]if isinstance(ex,(RuntimeError,ValueError,AssertionError))else type(ex).__name__
  save()
 def wb(path,method='GET',body=None,token='WB_TOKEN_3',host='marketplace-api.wildberries.ru',params=None):
  r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ[token]},timeout=(10,45))
  if not r.ok:raise ValueError('WB read HTTP '+str(r.status_code))
  return r.json()
 stage('stock_msk',lambda:read_stock([ART],'msk'))
 def native():
  rd=Reader();ps=rd.pages('/entity/product',{'filter':'article='+ART});assert len(ps)==1;href=ps[0]['meta']['href'];e['product_id']=ps[0]['id']
  r=requests.get(BASE+'/report/byoperations/reserve',params={'filter':'assortment='+href,'limit':1000},headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip'},timeout=(10,45));assert r.ok,'Native reserve report HTTP '+str(r.status_code)
  j=r.json();assert len(j['rows'])==j['meta']['size'],'Reserve coverage incomplete'
  return dict(observed_at=stamp(),rows=[dict(moment=z.get('moment'),reserve=z.get('reserve'),store=z.get('store'),operation=z.get('operation'))for z in j['rows']])
 stage('native_reserve_operations',native)
 def status():return dict(observed_at=stamp(),**wb('/api/v3/orders/status','POST',{'orders':IDS}))
 stage('order_statuses',status)
 def freshorders():
  j=wb('/api/v3/orders/new');assert isinstance(j.get('orders'),list)
  return dict(observed_at=stamp(),total_new_count=len(j['orders']),rows=[{k:z.get(k)for k in('id','createdAt','article','nmId','chrtId','warehouseId','supplyId')}for z in j['orders']if z.get('nmId')==NM or str(z.get('article','')).casefold()==ART.casefold()])
 stage('current_new_orders',freshorders)
 def stock():
  out=[]
  for tok,wh,chrt in [('WB_TOKEN_1',1863255,1662451607),('WB_TOKEN_2',854652,311441930),('WB_TOKEN_3',2126188,2205269897)]:
   j=wb('/api/v3/stocks/'+str(wh),'POST',{'chrtIds':[chrt]},token=tok);out.append(dict(cabinet=tok,warehouse=wh,chrt_id=chrt,observed_at=stamp(),response=j));time.sleep(1)
  return out
 stage('published_stocks',stock)
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0,moysklad_writes=0,telegram_calls=0)))
if __name__=='__main__':main()

