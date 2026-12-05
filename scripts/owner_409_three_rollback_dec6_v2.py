"""Three approved40933588 cuts only;52759analysisreadonly."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
ROOT='china_agent:owner_409_three_rollback:2026-12-06:v1'
CID=40933588
PLAN=[(1473243903,30,28),(1473243915,31,29),(1473243918,32,30)]
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized'] and a['campaign_id']==CID and a['plan']==[list(x)for x in PLAN] and a['telegram_send']is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 prior=c.get(ROOT+':execution')
 assert prior and prior['status']=='blocked' and prior['wb_writes']==0 and not prior['steps'],'Prior attempt not safely blocked'
 if c.get(ROOT+':execution_v2'):print('Existing recovery execution; no replay');return
 e=dict(status='preflight',created_at=stamp(),wb_writes=0,steps={},price_writes=0,funding_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution_v2',e)
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v4/fullstats')or m=='POST'and p=='/api/advert/v1/bids/min')
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside three cuts scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://advert-api.wildberries.ru'+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
   except requests.RequestException:
    if not permit and attempt<2:time.sleep(3);continue
    raise ValueError('WB unavailable; no write replay')from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def save():c.put(ROOT+':execution_v2',e)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(l,r):return {k:projection(v)for k,v in l.items()}=={k:projection(v)for k,v in r.items()}
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other control busy'
  known=c.get('china_agent:owner_maya11_merge:2026-12-06:v1:execution')
  assert known and known['status']=='verified'
  ids=sorted(set(map(int,known['before']))|{CID,41967612})
  before=states(ids);cp=before[str(CID)]
  assert cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=False,recommendations=True)
  nms={n['nm_id']:n for n in cp['nm_settings']};wanted=[nm for nm,old,target in PLAN]+[1473243901,1473243911]
  quote=api('/api/advert/v1/bids/min','POST',{'advert_id':CID,'nm_ids':wanted,'payment_type':'cpc','placement_types':['recommendation']})
  minima={r['nm_id']:next(b['value']for b in r['bids']if b['type']=='recommendation'and b['currency']=='CNY')for r in quote['bids']}
  assert set(minima)==set(wanted)
  expected=copy.deepcopy(before);updates=[];skipped=[]
  for nm,old,target in PLAN:
   assert nm in nms and nms[nm]['bids_kopecks']['recommendations']in(old,target),'Unexpected bid'
   assert 0<minima[nm]<=target
   if nms[nm]['bids_kopecks']['recommendations']==target:skipped.append(nm);continue
   updates.append(dict(nm_id=nm,bid_kopecks=target,placement='recommendations'))
   next(n for n in expected[str(CID)]['nm_settings']if n['nm_id']==nm)['bids_kopecks']['recommendations']=target
  stats=api('/api/advert/v4/fullstats',params={'advertIds':'40933588,41967612','beginDate':'2026-12-04','endDate':'2026-12-06'})
  e.update(before=before,minima=quote,typed_baseline=stats,already_done=skipped,preflight_completed_at=stamp());save()
  assert same(states(ids),before),'Concurrent settings change'
  if updates:
   authority();key=ROOT+':step:bids';body={'bids':[{'advert_id':CID,'nm_bids':updates}]}
   j=dict(status='submitting',request=body,submitted_at=stamp());assert c.create(key,j)
   e['steps']['bids']=key;save();permit=('advert-api.wildberries.ru','PATCH','/api/advert/v1/bids',body,None)
   try:
    e['wb_writes']+=1;save();res=api('/api/advert/v1/bids','PATCH',body)
    j.update(status='accepted',response=res);c.put(key,j)
   except Exception as ex:
    j.update(status='uncertain',reason=str(ex)[:180]);c.put(key,j);raise
   finally:permit=None
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   after=states(ids)
   if same(after,expected):break
  assert same(after,expected),'Readback mismatch; no repeated write'
  if updates:j.update(status='verified',after=after[str(CID)],verified_at=stamp());c.put(key,j)
  receipt=ROOT+':campaign:'+str(CID);c.put(receipt,dict(status='verified',before=before[str(CID)],after=after[str(CID)],verified_at=stamp(),execution_key=ROOT+':execution_v2'))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=receipt;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=after[str(CID)],other_campaigns_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status='verified',wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:
  e.update(status='needs_readback'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
