import json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_hour13_reload:2026-12-03:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request')
 assert scope and scope['owner_id']==5122667182 and scope['read_only'] and scope['telegram_sends']==0
 assert datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if (c.get(ROOT+':result')or{}).get('status')=='complete':print('Existing completed read; no replay');return
 orig=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  assert private or m=='GET'and u.hostname=='marketplace-api.wildberries.ru'and u.path=='/api/v3/orders','Read-only order endpoint scope'
  return orig(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 e=dict(status='reading',started_at=stamp(),wb_writes=0,telegram_calls=0)
 c.put(ROOT+':result',e)
 try:
  validate_identity(c,WB())
  start=datetime.fromisoformat(scope['start_msk']);end=datetime.fromisoformat(scope['end_msk'])
  base=c.get(scope['baseline_key']);assert base['cabinet']=='token_3' or base['cabinet']=='china','Cabinet mismatch'
  baseline=[r for r in base['orders']['0']['rows'] if start<=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00'))<end]
  rows={};cursor=0
  for page in range(12):
   response=requests.get('https://marketplace-api.wildberries.ru/api/v3/orders',params=dict(limit=1000,next=cursor,dateFrom=int(start.timestamp()),dateTo=int(end.timestamp())),headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   assert response.ok,'Orders HTTP '+str(response.status_code)
   data=response.json();part=data.get('orders');assert isinstance(part,list)
   for r in part:
    at=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00'))
    if start<=at<end:rows[r['id']]={k:r.get(k)for k in('id','nmId','article','createdAt','convertedPrice','convertedCurrencyCode')}
   nxt=data.get('next')
   if not part or not nxt:break
   assert nxt!=cursor;cursor=nxt;time.sleep(.7)
  else:raise ValueError('Order pagination incomplete')
  old={r['id']for r in baseline};new=set(rows)
  assert all(r['convertedCurrencyCode']==156 and isinstance(r['convertedPrice'],(int,float))for r in rows.values()),'CNY coverage'
  e.update(status='complete',observed_at=stamp(),baseline_key=scope['baseline_key'],baseline_observed_at=base['orders']['0']['observed_at'],baseline_count=len(baseline),count=len(rows),amount_cny=round(sum(r['convertedPrice']for r in rows.values())/100,2),added_ids=sorted(new-old),missing_previous_ids=sorted(old-new),rows=list(rows.values()),baseline_rows=baseline,completed_at=stamp())
  c.put(ROOT+':result',e);print(json.dumps({k:e[k]for k in('status','baseline_count','count','amount_cny','added_ids','missing_previous_ids','wb_writes','telegram_calls')}))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:180],completed_at=stamp());c.put(ROOT+':result',e);raise
if __name__=='__main__':main()
