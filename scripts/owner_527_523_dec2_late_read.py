"""Exact four decliners owner read-only investigation."""
import os,json,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_hourly_sales_read import read_orders,select_rows
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from china_wb_evidence import normalize_funnel
ROOT='china_agent:owner_527_523:2026-12-02:late:v1'
c=Cache();scope=c.get(ROOT+':request')['scope'];ids={x['nm_id']for x in scope};assert ids=={1473243901,1473244345} and not c.get(ROOT+':collection')
validate_identity(c,WB());e=dict(status='reading',started_at=stamp(),data={},errors={},wb_writes=0,moysklad_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
orig=requests.sessions.Session.request
def guard(s,method,url,*args,**kw):
 u=urlparse(url);m=method.upper()
 ok=url.startswith(c.url)and m in('GET','POST','PATCH')or u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path in('/api/v3/warehouses','/api/v3/orders')or m=='POST'and u.path.startswith('/api/v3/stocks/'))or u.hostname=='advert-api.wildberries.ru'and (m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v3/fullstats')or m=='POST'and u.path in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='seller-analytics-api.wildberries.ru'and m=='POST'and u.path=='/api/analytics/v3/sales-funnel/products'
 assert ok,'Read-only exact diagnosis';return orig(s,m,url,*args,**kw)
requests.sessions.Session.request=guard
def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
def api(host,path,params=None,body=None):
 time.sleep(1);r=requests.request('POST'if body is not None else'GET','https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
def stage(k,fn):
 try:e['data'][k]=fn()
 except Exception as ex:e['errors'][k]=str(ex)[:220]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__
 save()
def prices():
 allrows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params=dict(limit=1000,offset=0))['data']['listGoods'];assert len(allrows)<1000;rows=[x for x in allrows if x['nmID']in ids];assert {x['nmID']for x in rows}==ids;return dict(observed_at=stamp(),rows=rows)
stage('prices',prices)
stage('stock_msk',lambda:read_stock([x['article']for x in scope],'msk'))
stage('stock_gua',lambda:read_stock([x['article']for x in scope],'guangzhou'))
stage('warehouses',lambda:api('marketplace-api.wildberries.ru','/api/v3/warehouses'))
def pub():
 chars=[z['sizeID']for g in e['data']['prices']['rows']for z in g['sizes']]
 return [dict(warehouse_id=w['id'],observed_at=stamp(),**api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),body=dict(chrtIds=chars)))for w in e['data']['warehouses']if not w.get('isDeleting')]
stage('published',pub)
stage('campaign_catalogue',lambda:api('advert-api.wildberries.ru','/adv/v1/promotion/count'))
def campaigns():
 wanted=sorted({x['advertId']for g in e['data']['campaign_catalogue']['adverts']if g['status']in(9,11)for x in g['advert_list']});cs=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params=dict(ids=','.join(map(str,wanted))))['adverts'];assert {x['id']for x in cs}==set(wanted);return dict(observed_at=stamp(),rows=[x for x in cs if any(z['nm_id']in ids for z in x['nm_settings'])])
stage('campaigns',campaigns)
def ads():
 wanted=sorted({x['id']for x in e['data']['campaigns']['rows']}|{40933588,41332083,41967612})
 raw=api('advert-api.wildberries.ru','/adv/v3/fullstats',params=dict(ids=','.join(map(str,wanted)),beginDate='2026-11-25',endDate='2026-12-02'))
 return dict(observed_at=stamp(),requested=wanted,missing=sorted(set(wanted)-{x['advertId']for x in raw}),rows=raw)
stage('advertising',ads)
def funnel():
 selected=dict(start='2026-12-02',end='2026-12-02');past=dict(start='2026-12-01',end='2026-12-01')
 body=dict(selectedPeriod=selected,pastPeriod=past,nmIds=sorted(ids),brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy=dict(field='openCard',mode='desc'),limit=1000,offset=0)
 raw=api('seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products',body=body);assert raw['data']['currency']=='CNY';rows=normalize_funnel(raw['data']['products'],selected,past,ROOT+':funnel');return dict(observed_at=stamp(),rows=rows,raw=raw,delay_hours=2,past_is_full_day=True)
stage('funnel',funnel)

def budgets():
 wanted=[x['id']for x in e['data']['campaigns']['rows']]
 return dict(observed_at=stamp(),requested=wanted,raw=api('advert-api.wildberries.ru','/api/advert/v2/budget',body=dict(advertIds=wanted)))
stage('budgets',budgets)
def minima():
 out=[]
 for cp in e['data']['campaigns']['rows']:
  for zone,kind in [('search','search'),('recommendations','recommendation')]:
   nms=[n['nm_id']for n in cp['nm_settings']if n['nm_id']in ids and n['bids_kopecks'].get(zone,0)>0]
   if nms:
    out.append(dict(cid=cp['id'],placement=zone,observed_at=stamp(),raw=api('advert-api.wildberries.ru','/api/advert/v1/bids/min',body=dict(advert_id=cp['id'],nm_ids=nms,payment_type='cpc',placement_types=[kind]))))
 return out
stage('minimums',minima)
tz=ZoneInfo('Europe/Moscow');cut=datetime.now(tz).replace(second=0,microsecond=0);e['cutoff_msk']=cut.isoformat()
for offset in (0,1,7):
 end=cut-timedelta(days=offset);start=end.replace(hour=0,minute=0)
 def orders(start=start,end=end):
  raw=read_orders(lambda path,params:api('marketplace-api.wildberries.ru',path,params=params),start,end);rows=[x for x in select_rows(raw.values(),start,end)if x['nmId']in ids]
  return dict(rows=rows,complete=True,cutoff=end.isoformat(),scope='FBS created orders all current statuses, not buyouts')
 stage('orders_'+str(offset),orders)

e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0)))
