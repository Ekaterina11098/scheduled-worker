"""Owner requested cabinet-wide current sales review, read-only and no Telegram."""
import os,json,time
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_hourly_sales_read import read_orders,select_rows,aggregate
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_sales_review:2026-12-02:evening_orders:v1'
c=Cache();request=c.get(ROOT+':request');assert request['readonly'] and request['owner_id']==5122667182
if c.get(ROOT+':collection'):raise ValueError('Existing snapshot; no repeated polling')
validate_identity(c,WB());e=dict(status='reading',data={},errors={},wb_writes=0,telegram_calls=0,started_at=stamp());assert c.create(ROOT+':collection',e)
def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
original=requests.sessions.Session.request
def guard(s,method,url,*a,**kw):
 u=urlparse(url);m=method.upper()
 private=url.startswith(c.url)and m in('GET','POST','PATCH')
 wb=(u.hostname=='marketplace-api.wildberries.ru'and m=='GET'and u.path=='/api/v3/orders')or(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v3/fullstats')or m=='POST'and u.path=='/api/advert/v2/budget'))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='seller-analytics-api.wildberries.ru'and m=='POST'and u.path=='/api/analytics/v3/sales-funnel/products')
 assert private or wb,'Read-only scope';return original(s,m,url,*a,**kw)
requests.sessions.Session.request=guard
def api(host,path,params=None,body=None):
 time.sleep(.8);r=requests.request('POST'if body is not None else'GET','https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache'},timeout=(10,60))
 assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
def stage(k,fn):
 try:e['data'][k]=fn()
 except Exception as ex:e['errors'][k]=str(ex)[:250]if isinstance(ex,(ValueError,RuntimeError,AssertionError))else type(ex).__name__
 save()
tz=ZoneInfo('Europe/Moscow');now=datetime.now(tz);cut=now.replace(second=0,microsecond=0);assert str(cut.date())=='2026-12-02';e['cutoff_msk']=cut.isoformat()
for offset in(0,1,7):
 end=cut-timedelta(days=offset);start=end.replace(hour=0,minute=0)
 def orders(start=start,end=end):
  raw=read_orders(lambda path,params:api('marketplace-api.wildberries.ru',path,params=params),start,end);rows=select_rows(raw.values(),start,end)
  return dict(rows=rows,aggregate=aggregate(rows),period_from=start.isoformat(),cutoff=end.isoformat(),observed_at=stamp(),complete=True,scope='FBS created orders all current statuses, not realized buyouts')
 stage('orders_'+str(offset),orders)

e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],cutoff_msk=e['cutoff_msk'],wb_writes=0,telegram_calls=0)))
