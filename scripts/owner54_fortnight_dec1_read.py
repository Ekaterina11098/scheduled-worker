"""Owner requested model54 order-cohort buyouts and cancellations for14completeddays. Read-only."""
import os,json,time
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner54_fortnight:2026-12-01:v1'
NM=1473243907
ARTICLE='54-NoelBag-ginger'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();prior=c.get(ROOT+':collection')
 if prior:print(json.dumps(dict(existing=True,status=prior['status'])));return
 validate_identity(c,WB());e=dict(status='reading',article=ARTICLE,nm_id=NM,period_from='2026-11-17',period_to='2026-11-30',data={},errors={},started_at=stamp(),wb_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
 original=requests.sessions.Session.request
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url)and m in('GET','POST','PATCH')
  wb=(u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/orders'or m=='POST'and u.path=='/api/v3/orders/status'))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')
  assert private or wb,'Read-only scope';return original(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 def stage(key,fn):
  try:e['data'][key]=fn()
  except Exception as ex:e['errors'][key]=str(ex)[:220]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  time.sleep(1);r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 def identity():
  rows=[]
  for offset in range(0,4000,1000):
   part=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params=dict(limit=1000,offset=offset))['data']['listGoods'];rows.extend(z for z in part if z['nmID']==NM)
   if len(part)<1000:break
  assert len(rows)==1 and rows[0]['vendorCode']==ARTICLE and rows[0]['currencyIsoCode4217']=='CNY'
  return dict(observed_at=stamp(),row=rows[0])
 stage('identity',identity)
 def orders():
  assert 'identity'in e['data']
  tz=ZoneInfo('Europe/Moscow');start=datetime(2026,11,17,tzinfo=tz);end=datetime(2026,12,1,tzinfo=tz);cur=0;rows={};total=0
  for page in range(40):
   j=api('marketplace-api.wildberries.ru','/api/v3/orders',params=dict(dateFrom=int(start.timestamp()),dateTo=int(end.timestamp())-1,next=cur,limit=1000));part=j['orders'];total+=len(part)
   for r in part:
    at=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00')).astimezone(tz)
    if r['nmId']==NM and start<=at<end:
     assert r['article']==ARTICLE
     rows[r['id']]={k:r.get(k)for k in('id','nmId','article','createdAt','convertedPrice','convertedCurrencyCode','warehouseId','rid')}
   nxt=j.get('next')
   if not part or not nxt:break
   assert nxt!=cur;cur=nxt
  else:raise ValueError('Order pagination incomplete')
  return dict(observed_at=stamp(),rows=list(rows.values()),scanned=total,pages=page+1,basis='FBS created cohort17–30Nov MSK allstatuses, deduplicated order ID')
 stage('orders',orders)
 def statuses():
  ids=[r['id']for r in e['data']['orders']['rows']];out=[]
  for i in range(0,len(ids),1000):out+=api('marketplace-api.wildberries.ru','/api/v3/orders/status','POST',body={'orders':ids[i:i+1000]})['orders']
  assert {r['id']for r in out}==set(ids);return dict(observed_at=stamp(),rows=out)
 stage('statuses',statuses)
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
