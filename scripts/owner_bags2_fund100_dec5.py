"""One explicitly authorized100CNY deposit; no analytical checks or other business writes."""
import os,time,json,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_bags2_fund100:2026-12-05:v1'
CID=41055480
def main():
 c=Cache();a=c.get(ROOT+':approval');assert a['owner_id']==5122667182 and a['execution_authorized']and a['amount_cny']==100 and a['campaign_id']==CID and a['unconditional_owner_decision']and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 if c.get(ROOT+':deposit'):print('Existing deposit journal; never repeat');return
 validate_identity(c,WB());original=requests.sessions.Session.request;permit=False;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p=='/adv/v1/balance'or m=='POST'and p=='/api/advert/v2/budget'and kw.get('json')=={'advertIds':[CID]})
  write=permit and u.hostname=='advert-api.wildberries.ru'and m=='POST'and p=='/adv/v1/budget/deposit'and u.query=='id='+str(CID)and kw.get('json',{}).get('sum')==100
  assert private or read or write,'Only approved100CNY transaction';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None):
  time.sleep(.8);r=requests.request(method,'https://advert-api.wildberries.ru'+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path.split('?')[0]+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def cash():
  rr=api('/api/advert/v2/budget','POST',{'advertIds':[CID]})['adverts'];assert len(rr)==1 and rr[0]['advertId']==CID and rr[0]['currency']=='CNY';return rr[0]['total']
 try:
  for attempt in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other transaction in progress'
  before=cash();wallet=api('/adv/v1/balance');assert wallet['currency']=='CNY';source=0 if wallet.get('balance',0)>=100 else 1 if wallet.get('net',0)>=100 else None;assert source is not None,'Insufficient available advertising funds'
  j=dict(status='submitting',created_at=stamp(),campaign_id=CID,amount_cny=100,before_budget=before,approval_key=ROOT+':approval',telegram_calls=0,wb_writes=1,execution_basis='Explicit owner decision, no additional analytical preflight')
  assert c.create(ROOT+':deposit',j),'Never repeat submitted deposit'
  try:
   permit=True;response=api('/adv/v1/budget/deposit?id='+str(CID),'POST',{'sum':100,'type':source});permit=False;j.update(status='accepted',response=response);c.put(ROOT+':deposit',j)
   for delay in(1,3,5,8):
    time.sleep(delay);after=cash()
    if before+95<=after<=before+100:break
   else:raise ValueError('Uncertain budget readback; never repeat deposit')
   j.update(status='verified',after_budget=after,verified_at=stamp());c.put(ROOT+':deposit',j);assert c.get(ROOT+':deposit')==j
   print(json.dumps(dict(status='verified',before=before,after=after,amount_cny=100,telegram_calls=0)))
  except Exception as ex:
   permit=False;j.update(status='uncertain',reason=type(ex).__name__+': '+str(ex)[:180]);c.put(ROOT+':deposit',j);raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
