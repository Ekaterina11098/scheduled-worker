"""Owner requested cabinet-wide current sales review, read-only and no Telegram."""
import os,json,time
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_hourly_sales_read import read_orders,select_rows,aggregate
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_sales_review:2026-12-02:current:v2'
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
def catalogue():
 rows=[]
 for off in range(0,5000,1000):
  part=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',dict(limit=1000,offset=off))['data']['listGoods'];rows+=part
  if len(part)<1000:break
 else:raise ValueError('Catalogue incomplete')
 assert all(x['currencyIsoCode4217']=='CNY'for x in rows)
 return dict(rows=rows,observed_at=stamp())
stage('prices',catalogue)
stage('ad_catalogue',lambda:api('advert-api.wildberries.ru','/adv/v1/promotion/count'))
def campaigns():
 ids=sorted({n['advertId']for g in e['data']['ad_catalogue']['adverts']if g['status']in(9,11)for n in g['advert_list']});rows=api('advert-api.wildberries.ru','/api/advert/v2/adverts',dict(ids=','.join(map(str,ids))))['adverts'];assert {x['id']for x in rows}==set(ids)
 return dict(rows=rows,observed_at=stamp())
stage('campaigns',campaigns)
def ads():
 ids=sorted({n['advertId']for g in e['data']['ad_catalogue']['adverts']for n in g['advert_list']});rows=[]
 for off in range(0,len(ids),50):rows+=api('advert-api.wildberries.ru','/adv/v3/fullstats',dict(ids=','.join(map(str,ids[off:off+50])),beginDate='2026-12-02',endDate='2026-12-02'))
 return dict(rows=rows,requested_ids=ids,missing_ids=sorted(set(ids)-{r['advertId']for r in rows}),observed_at=stamp())
stage('advertising',ads)
stage('budgets',lambda:dict(observed_at=stamp(),**api('advert-api.wildberries.ru','/api/advert/v2/budget',body=dict(advertIds=[x['id']for x in e['data']['campaigns']['rows']]))))
class Adapter:
 def get(self,k):return c.get(k)
 def save(self,k,v):return c.put(k,v)
 def db(self,m,t,params=None,body=None,prefer=None):
  assert t=='telegram_api_cache';return c.req(m,params,body,prefer)
def funnel():
 selected=dict(start='2026-12-02',end='2026-12-02');past=dict(start='2026-11-25',end='2026-11-25');body=dict(selectedPeriod=selected,pastPeriod=past,nmIds=[],brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy=dict(field='openCard',mode='desc'),limit=1000,offset=0)
 rr=Reports(Adapter()).request(FUNNEL,body);assert rr['available'],'Funnel unavailable '+str(rr.get('status'))
 data=rr['data']['data'];assert data['currency']=='CNY' and len(data['products'])<1000
 return dict(rows=normalize_funnel(data['products'],selected,past,ROOT+':funnel'),observed_at=rr['observed_at'],complete=True,scope='whole cabinet delayed daily funnel; past is full day NOT same-clock',update_delay_hours=2)
stage('funnel',funnel)
e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],cutoff_msk=e['cutoff_msk'],wb_writes=0,telegram_calls=0)))
