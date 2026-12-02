"""Read-only recheck of old539 stock after owner screenshot; never repeats zero write."""
import os,json,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_539_stock_recheck:2026-12-02:v1'
c=Cache();a=c.get(ROOT+':request');assert a['readonly']and a['owner_id']==5122667182
assert not c.get(ROOT+':collection');validate_identity(c,WB());e=dict(status='reading',started_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
original=requests.sessions.Session.request
def guard(s,method,url,*args,**kw):
 u=urlparse(url);m=method.upper();private=url.startswith(c.url)and m in('GET','POST','PATCH')
 read=u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/'))or u.hostname=='seller-analytics-api.wildberries.ru'and m=='POST'and u.path in('/api/analytics/v1/stocks-report/wb-warehouses','/api/analytics/v1/stocks-report/seller-warehouses')
 assert private or read;return original(s,m,url,*args,**kw)
requests.sessions.Session.request=guard
def api(host,path,method='GET',body=None):
 time.sleep(1);r=requests.request(method,'https://'+host+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache,no-store'},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return dict(http_status=r.status_code,data=r.json()if r.content else None,observed_at=stamp())
def stage(k,fn):
 try:e['data'][k]=fn()
 except Exception as ex:e['errors'][k]=str(ex)[:250]
 save()
def fbs():
 ws=api('marketplace-api.wildberries.ru','/api/v3/warehouses')['data'];rows=[]
 for w in ws:
  r=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),'POST',dict(chrtIds=[2205269284]));rows.append(dict(warehouse=w,**r))
 return dict(rows=rows,observed_at=stamp())
stage('fbs',fbs)
stage('seller_analytics',lambda:api('seller-analytics-api.wildberries.ru','/api/analytics/v1/stocks-report/seller-warehouses','POST',dict(nmIds=[1473243449],limit=250000,offset=0)))
time.sleep(21)
stage('fbw_analytics',lambda:api('seller-analytics-api.wildberries.ru','/api/analytics/v1/stocks-report/wb-warehouses','POST',dict(nmIds=[1473243449],limit=250000,offset=0)))
e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0)))
