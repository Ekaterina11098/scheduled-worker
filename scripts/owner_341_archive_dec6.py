"""Archive only owner approved CPM42499736; preserve members and all CPC."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
ROOT='china_agent:owner_341_archive:2026-12-06:v1'
CID=41680341
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['execution_authorized'] and a['owner_id']==5122667182 and a['campaign_id']==CID and a['action']=='archive' and a['telegram_send']is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; no replay');return
 e=dict(status='preflight',created_at=stamp(),wb_writes=0,telegram_calls=0,funding_writes=0,bid_writes=0,price_writes=0,stock_writes=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/') and (p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH') or m=='GET' and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='advert-api.wildberries.ru' and m=='GET' and p in('/adv/v1/promotion/count','/api/advert/v2/adverts')
  write=permit is not None and permit==(u.hostname,m,p,kw.get('params'))
  assert private or read or write,'Transport outside archive scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.get('https://advert-api.wildberries.ru'+path,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if not permit and attempt<2:time.sleep(3);continue
    raise ValueError('WB unavailable; no write replay')from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',{'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def save():c.put(ROOT+':execution',e)
 def equal(x,y):return {k:projection(v)for k,v in x.items()}=={k:projection(v)for k,v in y.items()}
 def coverage(cs,cp):
  result=[]
  for n in cp['nm_settings']:
   alternatives=[int(cid)for cid,cc in cs.items()if int(cid)!=CID and cc['status']==9 and cc['currency']=='CNY'and cc['settings']['payment_type']=='cpc'and any(z['nm_id']==n['nm_id']for z in cc['nm_settings'])]
   assert alternatives,'Member without alternative active CPC'
   result.append(dict(nm_id=n['nm_id'],active_other_campaigns=alternatives))
  assert len(result)==1 and result[0]['nm_id']==1473244355;return result
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other transaction busy'
  known=c.get('china_agent:owner_maya11_merge:2026-12-06:v1:execution');assert known and known['status']=='verified'
  ids=sorted(set(map(int,known['before']))|{CID,42497529})
  before=states(ids);cp=before[str(CID)]
  assert cp['currency']=='CNY' and cp['settings']['payment_type']=='cpc' and cp['status']in(7,9,11),'Unexpected campaign state'
  cov=coverage(before,cp)
  e.update(before=before,coverage_before=cov,preflight_completed_at=stamp());save()
  assert equal(states(ids),before),'Concurrent campaign change'
  expected=copy.deepcopy(before);expected[str(CID)]['status']=7
  if cp['status']in(9,11):
   authority();key=ROOT+':step:archive'
   j=dict(status='submitting',submitted_at=stamp(),request=dict(method='GET',path='/adv/v0/stop',params={'id':CID}),before=cp)
   assert c.create(key,j),'Never repeat submitted archive';e['step_key']=key;save()
   permit=('advert-api.wildberries.ru','GET','/adv/v0/stop',{'id':CID})
   try:
    e['wb_writes']+=1;save();response=api('/adv/v0/stop',{'id':CID});j.update(status='accepted',response=response);c.put(key,j)
   except Exception as ex:
    j.update(status='uncertain',reason=str(ex)[:180]);c.put(key,j);raise
   finally:permit=None
  for delay in(0,2,4,8,12):
   if delay:time.sleep(delay)
   after=states(ids)
   if equal(after,expected):break
  assert equal(after,expected),'Archive readback mismatch; no repeated action'
  cov=coverage(after,after[str(CID)])
  if e.get('step_key'):
   j.update(status='verified',after=after[str(CID)],verified_at=stamp());c.put(e['step_key'],j)
  receipt=ROOT+':campaign:'+str(CID);c.put(receipt,dict(status='verified',before=cp,after=after[str(CID)],execution_key=ROOT+':execution',verified_at=stamp()))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=receipt;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=after[str(CID)],coverage_after=cov,other_campaigns_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status='verified',wb_writes=e['wb_writes'],coverage=len(cov),telegram_calls=0)))
 except Exception as ex:
  e.update(status='needs_readback'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
