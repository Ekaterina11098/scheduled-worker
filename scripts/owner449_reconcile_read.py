"""449 read-only reconciliation of week advertising, order cohort and later financial sales."""
import os,json,time
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_wb_evidence import Reports,FINANCE
ROOT='china_agent:owner449_reconcile:2026-12-01:v1'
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
  tz=ZoneInfo('Europe/Moscow');start=datetime(2026,11,23,tzinfo=tz);end=datetime(2026,11,30,tzinfo=tz);cur=0;rows={};total=0
  for page in range(12):
   j=api('marketplace-api.wildberries.ru','/api/v3/orders',params=dict(dateFrom=int(start.timestamp()),dateTo=int(end.timestamp()),next=cur,limit=1000));part=j['orders'];total+=len(part)
   for r in part:
    at=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00')).astimezone(tz)
    if r['nmId']==NM and start<=at<end:rows[r['id']]={k:r.get(k)for k in('id','nmId','article','createdAt','convertedPrice','convertedCurrencyCode','warehouseId','rid')}
   nxt=j.get('next')
   if not part or not nxt:break
   assert nxt!=cur;cur=nxt
  else:raise ValueError('Order pagination incomplete')
  return dict(observed_at=stamp(),rows=list(rows.values()),scanned=total,pages=page+1,basis='FBS created cohort23–29Nov, allcurrentstatuses')
 stage('orders',orders)
 def statuses():
  ids=[r['id']for r in e['data']['orders']['rows']];out=[]
  for i in range(0,len(ids),1000):out+=api('marketplace-api.wildberries.ru','/api/v3/orders/status','POST',body={'orders':ids[i:i+1000]})['orders']
  assert {r['id']for r in out}==set(ids);return dict(observed_at=stamp(),rows=out)
 stage('statuses',statuses)
 def ads():
  wanted=request['campaign_ids'];rows=[]
  for i in range(0,len(wanted),50):rows+=api('advert-api.wildberries.ru','/adv/v3/fullstats',params=dict(ids=','.join(map(str,wanted[i:i+50])),beginDate='2026-11-23',endDate='2026-11-29'))
  result=[];returned=[]
  for cp in rows:
   returned.append(cp['advertId'])
   for d in cp.get('days',[]):
    for app in d.get('apps',[]):
     for n in app.get('nms',[]):
      if n['nmId']==NM:result.append(dict(campaign_id=cp['advertId'],day=d['date'][:10],app=app['appType'],currency=cp.get('currency'),**n))
  return dict(observed_at=stamp(),rows=result,requested_ids=wanted,missing_campaign_ids=sorted(set(wanted)-set(returned)))
 stage('ads_week',ads)
 class Adapter:
  def get(self,k):return c.get(k)
  def save(self,k,v):return c.put(k,v)
  def db(self,m,t,params=None,body=None,prefer=None):
   assert t=='telegram_api_cache';return c.req(m,params,body,prefer)
 def finance():
  # Only scoped product financial rows persist, plus full-read coverage and terminal cursor.
  state=c.get(ROOT+':finance_progress')or dict(rows=[],rrd_id=0,pages=0,scanned=0,complete=False)
  if state['complete']:return state
  for _ in range(5):
   body=dict(dateFrom='2026-11-23',dateTo='2026-12-01',period='daily',limit=100000,rrdId=state['rrd_id'])
   for wait in range(4):
    rr=Reports(Adapter()).request(FINANCE,body)
    if rr.get('available'):break
    retry=rr.get('retry_at')
    if retry:
     secs=(datetime.fromisoformat(retry)-datetime.now(timezone.utc)).total_seconds()
     if 0<secs<=65:time.sleep(min(60,secs+1));continue
    raise ValueError('Finance unavailable '+str(rr.get('status'))+' retry '+str(retry))
   assert rr.get('available'),'Finance cooldown not completed'
   part=rr['data'];assert isinstance(part,list)
   if rr['status_code']==204:state.update(complete=True,completed_at=stamp());c.put(ROOT+':finance_progress',state);return state
   assert part,'Empty200 notterminal'
   for r in part:
    assert str(r.get('currency','')).upper()=='CNY','Finance currency mismatch'
    if int(r.get('nmId')or 0)==NM:state['rows'].append(r)
   last=max(int(r['rrdId'])for r in part);assert last>state['rrd_id'];state.update(rrd_id=last,pages=state['pages']+1,scanned=state['scanned']+len(part),observed_at=rr['observed_at'])
   c.put(ROOT+':finance_progress',state)
  raise ValueError('Finance pagination still incomplete; preservedcursor')
 stage('finance',finance)
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
