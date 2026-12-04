"""One bounded read of conversion-typed campaign statistics. No business mutations."""
import os,json,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_conversion_types:2026-12-04:v3'
def main():
 c=Cache();scope=c.get(ROOT+':request')
 assert scope and scope.get('read_only')is True and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':result'):print('Existing one-shot receipt; no replay');return
 validate_identity(c,WB())
 assert c.create(ROOT+':result',dict(status='reading',started_at=stamp(),wb_writes=0,telegram_calls=0))
 original=requests.sessions.Session.request
 def guard(s,method,url,*a,**kw):
  u=urlparse(url);method=method.upper()
  private=u.hostname==urlparse(c.url).hostname and method in('GET','POST') and u.path.startswith('/rest/v1/')
  wb=u.hostname=='advert-api.wildberries.ru' and method=='GET' and u.path=='/api/advert/v4/fullstats'
  assert private or wb,'Read-only conversion endpoint only'
  return original(s,method,url,*a,**kw)
 requests.sessions.Session.request=guard
 e=dict(started_at=stamp(),wb_writes=0,telegram_calls=0,endpoint='/api/advert/v4/fullstats')
 try:
  r=requests.get('https://advert-api.wildberries.ru/api/advert/v4/fullstats',params=dict(advertIds=','.join(map(str,scope['campaign_ids'])),beginDate=scope['begin_date'],endDate=scope['end_date']),headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55),allow_redirects=False)
  e['http_status']=r.status_code
  if not r.ok:e.update(status='unavailable',response_excerpt=r.text[:1000])
  else:
   data=r.json();assert isinstance(data,dict) and isinstance(data.get('rows'),list)
   assert all(x.get('advertId')in scope['campaign_ids'] for x in data['rows'])
   assert all(x.get('currency')=='CNY' for x in data['rows'])
   e.update(status='complete',data=data)
 except Exception as ex:e.update(status='failed',reason=type(ex).__name__+': '+str(ex)[:180])
 e['observed_at']=stamp();c.put(ROOT+':result',e);print(json.dumps(dict(status=e['status'],http=e.get('http_status'),rows=len(e.get('data',{}).get('rows',[])),wb_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
