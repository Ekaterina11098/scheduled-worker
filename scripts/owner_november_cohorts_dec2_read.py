"""449 read-only reconciliation of week advertising, order cohort and later financial sales."""
import os,json,time
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_wb_evidence import Reports,FINANCE
ROOT='china_agent:owner_november_cohorts:2026-12-02:v1'
NM=1473244342
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();request=c.get(ROOT+':request');assert request['owner_id']==5122667182 and request['readonly']
 prior=c.get(ROOT+':collection')
 if prior and prior['status']=='complete':print('Already complete; no repeated reads');return
 validate_identity(c,WB());e=prior or dict(status='reading',started_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0)
 original=requests.sessions.Session.request
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  wb=(u.hostname=='advert-api.wildberries.ru'and m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v3/fullstats'))or(u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/orders'or m=='POST'and u.path=='/api/v3/orders/status'))or(u.hostname=='finance-api.wildberries.ru'and m=='POST'and u.path=='/api/finance/v1/sales-reports/detailed')
  assert private or wb,'Read-only exact scope';return original(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 if not prior:assert c.create(ROOT+':collection',e)
 def stage(k,fn):
  if k in e['data']:return
  try:e['data'][k]=fn();e['errors'].pop(k,None)
  except Exception as ex:e['errors'][k]=str(ex)[:220]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  time.sleep(1);r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 def orders():
  tz=ZoneInfo('Europe/Moscow');start=datetime(2026,11,6,tzinfo=tz);end=min(datetime.now(tz),datetime(2026,12,3,tzinfo=tz));cur=0;old=c.get('china_agent:owner_nov5_buyout:2026-12-02:v1:collection');assert old['status']=='complete' and len(old['data']['orders']['rows'])==346;rows={x['id']:x for x in old['data']['orders']['rows']};total=0
  for page in range(12):
   j=api('marketplace-api.wildberries.ru','/api/v3/orders',params=dict(dateFrom=int(start.timestamp()),dateTo=int(end.timestamp()),next=cur,limit=1000));part=j['orders'];total+=len(part)
   for r in part:
    at=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00')).astimezone(tz)
    if start<=at<end:rows[r['id']]={k:r.get(k)for k in('id','nmId','article','createdAt','convertedPrice','convertedCurrencyCode','warehouseId','rid')}
   nxt=j.get('next')
   if not part or not nxt:break
   assert nxt!=cur;cur=nxt
  else:raise ValueError('Order pagination incomplete')
  return dict(observed_at=stamp(),period_from='2026-11-05',cutoff_msk=end.isoformat(),rows=list(rows.values()),scanned=total,pages=page+1,basis='FBS created5Nov–2Dec cohorts allproducts allcurrentstatuses; Nov5 reused exact prior completed read')
 stage('orders',orders)
 def statuses():
  old=c.get('china_agent:owner_nov5_buyout:2026-12-02:v1:collection')
  out=list(old['data']['statuses']['rows']);old_ids={x['id']for x in out}
  ids=[r['id']for r in e['data']['orders']['rows']if r['id']not in old_ids]
  for i in range(0,len(ids),1000):
   key=ROOT+':status-part:'+str(i);part=c.get(key)
   if part is None:
    part=dict(observed_at=stamp(),rows=api('marketplace-api.wildberries.ru','/api/v3/orders/status','POST',body={'orders':ids[i:i+1000]})['orders']);assert c.create(key,part)
   assert {x['id']for x in part['rows']}==set(ids[i:i+1000]);out+=part['rows']
  assert {r['id']for r in out}=={r['id']for r in e['data']['orders']['rows']}
  return dict(observed_at=stamp(),rows=out,reused_nov5_statuses_at=old['data']['statuses']['observed_at'])

 stage('statuses',statuses)
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
