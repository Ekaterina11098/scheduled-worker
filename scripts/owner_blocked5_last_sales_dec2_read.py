"""Read-only last sale evidence for exact owner-selected blocked products."""
import os,json,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_wb_evidence import Reports,FINANCE
ROOT='china_agent:owner_blocked5_last_sales:2026-12-02:v1'
c=Cache();auth=c.get(ROOT+':request');assert auth['readonly']and auth['owner_id']==5122667182
wanted=set(auth['nm_ids']);prior=c.get(ROOT+':collection');assert not prior,'Snapshot exists'
validate_identity(c,WB());e=dict(status='reading',data={},errors={},wb_writes=0,telegram_calls=0,started_at=stamp());assert c.create(ROOT+':collection',e)
def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
original=requests.sessions.Session.request
def guard(s,method,url,*args,**kw):
 u=urlparse(url);m=method.upper();private=url.startswith(c.url)and m in('GET','POST','PATCH')
 read=u.hostname=='statistics-api.wildberries.ru'and m=='GET'and u.path=='/api/v1/supplier/sales'or u.hostname=='finance-api.wildberries.ru'and m=='POST'and u.path=='/api/finance/v1/sales-reports/detailed'
 assert private or read,'Read-only exact scope';return original(s,m,url,*args,**kw)
requests.sessions.Session.request=guard
class Adapter:
 def get(self,k):return c.get(k)
 def save(self,k,v):return c.put(k,v)
 def db(self,m,t,params=None,body=None,prefer=None):
  assert t=='telegram_api_cache';return c.req(m,params,body,prefer)
def stats():
 r=requests.get('https://statistics-api.wildberries.ru/api/v1/supplier/sales',params=dict(dateFrom='2026-09-04',flag=0),headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60))
 assert r.ok,'Sales API HTTP '+str(r.status_code)
 part=r.json();assert isinstance(part,list)and len(part)<80000,'Sales pagination required'
 fields=('date','lastChangeDate','nmId','supplierArticle','saleID','warehouseType')
 return dict(rows=[{k:x.get(k)for k in fields}for x in part if x.get('nmId')in wanted],observed_at=stamp(),period_from='2026-09-04',scanned=len(part),complete=True,preliminary=True)
try:e['data']['sales']=stats()
except Exception as ex:e['errors']['sales']=str(ex)[:220]
save()
# Financial rows preserve sale date separately from order and report dates.
state=dict(rows=[],rrd_id=0,pages=0,scanned=0,complete=False,period_from='2026-09-04',period_to='2026-12-02')
try:
 for page in range(8):
  body=dict(dateFrom=state['period_from'],dateTo=state['period_to'],period='daily',limit=100000,rrdId=state['rrd_id'])
  for attempt in range(6):
   rr=Reports(Adapter()).request(FINANCE,body)
   if rr.get('available'):break
   retry=rr.get('retry_at');secs=(datetime.fromisoformat(retry)-datetime.now(timezone.utc)).total_seconds()if retry else 0
   assert 0<secs<=65,'Finance unavailable '+str(rr.get('status'))
   e['read_cooldown']=dict(seconds=secs,observed_at=stamp());save();time.sleep(min(60,secs+1))
  assert rr.get('available'),'Finance cooldown not completed'
  part=rr['data'];assert isinstance(part,list)
  if rr['status_code']==204 or not part:state.update(complete=True,completed_at=stamp());break
  for x in part:
   if int(x.get('nmId')or 0)in wanted:state['rows'].append(x)
  last=max(int(x['rrdId'])for x in part);assert last>state['rrd_id'];state.update(rrd_id=last,pages=state['pages']+1,scanned=state['scanned']+len(part),observed_at=rr['observed_at'])
  e['data']['finance']=state;save()
 else:raise ValueError('Finance pagination incomplete')
 e['data']['finance']=state
except Exception as ex:e['errors']['finance']=str(ex)[:220];e['data']['finance']=state
e.update(status='complete'if state['complete']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],finance_complete=state['complete'],wb_writes=0,telegram_calls=0)))
