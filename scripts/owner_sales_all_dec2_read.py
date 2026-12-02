"""Read-only availability and seven-day advertising evidence for owner cabinet review."""
import os,json,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_sales_review:2026-12-02:all_products:v1'
c=Cache();auth=c.get(ROOT+':request');assert auth['readonly'] and auth['owner_id']==5122667182
previous=c.get(ROOT+':collection')
assert previous and previous['status']=='partial' and set(previous['errors'])=={'stock_msk','stock_gua'}
src=c.get('china_agent:owner_sales_review:2026-12-02:current:v2:collection');assert src['status']=='complete'
validate_identity(c,WB());e=previous;e['status']='reading';e['errors']={}
def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
original=requests.sessions.Session.request
def guard(session,method,url,*args,**kw):
 u=urlparse(url);m=method.upper()
 private=url.startswith(c.url)and m in('GET','POST','PATCH')
 ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
 wb=(u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and u.path in('/api/v3/stocks/2126188','/api/v3/stocks/2373413'))or(u.hostname=='advert-api.wildberries.ru'and m=='GET'and u.path=='/adv/v3/fullstats')
 assert private or ms or wb,'Read-only scope';return original(session,m,url,*args,**kw)
requests.sessions.Session.request=guard
def stage(k,fn):
 try:
  if k not in e['data']:e['data'][k]=fn()
 except Exception as ex:e['errors'][k]=str(ex)[:220]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__
 save()
def api(host,path,params=None,body=None):
 time.sleep(1);r=requests.request('POST'if body is not None else'GET','https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
prices=src['data']['prices']['rows'];arts=sorted({x['vendorCode']for x in prices});chars=sorted({s['sizeID']for x in prices for s in x['sizes']})
stage('stock_msk',lambda:read_stock(arts,'msk'))
stage('stock_gua',lambda:read_stock(arts,'guangzhou'))
def pub():
 out={}
 for wh in(2126188,2373413):
  vals={}
  for off in range(0,len(chars),1000):
   r=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),body=dict(chrtIds=chars[off:off+1000]));vals.update({x['chrtId']:x['amount']for x in r['stocks']})
  out[str(wh)]=vals
 return dict(values=out,observed_at=stamp())
stage('published',pub)
def history():
 ids=src['data']['advertising']['requested_ids'];rows=[]
 for off in range(0,len(ids),50):rows+=api('advert-api.wildberries.ru','/adv/v3/fullstats',params=dict(ids=','.join(map(str,ids[off:off+50])),beginDate='2026-11-25',endDate='2026-12-01'))
 return dict(rows=rows,missing_ids=sorted(set(ids)-{x['advertId']for x in rows}),observed_at=stamp())
stage('history',history)
e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0,telegram_calls=0)))
