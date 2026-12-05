"""Owner527lower and59remove ONLY40933588; search41967612 preserved."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
ROOT='china_agent:owner_52759_apply:2026-12-06:v1'
CID=40933588
SEARCH=41967612
LOWER=1473243901
REMOVE=1473243911
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized'] and a['campaign_id']==CID and a['bid_nm']==LOWER and a['old_bid']==36 and a['target_bid']==28 and a['exclude_nm']==REMOVE
  assert a['preserve_search_campaign']==SEARCH and a['preserve_search_bid']==28 and a['telegram_send']is False and a['funding']is False and a['price_changes']is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; no replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,funding_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p=='/api/advert/v2/adverts'or m=='POST'and p in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside52759scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if not permit and attempt<2:time.sleep(3);continue
    raise ValueError('WB unavailable; no write replay')from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def save():c.put(ROOT+':execution',e)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(l,r):return {k:projection(v)for k,v in l.items()}=={k:projection(v)for k,v in r.items()}
 def prices(wanted):
  p=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':0})
  assert not p.get('error');rows=p['data']['listGoods'];assert len(rows)<1000
  out={str(x['nmID']):x for x in rows if x['nmID']in wanted};assert set(out)==set(map(str,wanted))
  assert all(x['currencyIsoCode4217']=='CNY'for x in out.values());return out
 def verify(expected):
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   actual=states(list(map(int,expected)))
   if same(actual,expected):return actual
  raise ValueError('WB readback mismatch; no repeated write')
 def txn(label,path,body):
  nonlocal permit
  authority();key=ROOT+':step:'+label
  j=dict(status='submitting',submitted_at=stamp(),path=path,method='PATCH',request=body);assert c.create(key,j),'Step previously submitted'
  e['steps'][label]=key;save();permit=('advert-api.wildberries.ru','PATCH',path,body,None)
  try:
   e['wb_writes']+=1;save();res=api('advert-api.wildberries.ru',path,'PATCH',body)
   j.update(status='accepted',response=res);c.put(key,j);return key,j
  except Exception as ex:
   j.update(status='uncertain',reason=str(ex)[:180]);c.put(key,j);raise
  finally:permit=None
 def done(k,j,after):j.update(status='verified',after=after,verified_at=stamp());c.put(k,j)
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other advertising transaction busy'
  known=c.get('china_agent:owner_maya11_merge:2026-12-06:v1:execution');assert known and known['status']=='verified'
  ids=sorted(set(map(int,known['before']))|{CID,SEARCH})
  cs=states(ids);before=copy.deepcopy(cs);cp=cs[str(CID)]
  assert cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=False,recommendations=True)
  sp=cs[str(SEARCH)];assert sp['status']==9 and sp['currency']=='CNY'and sp['settings']['placements']==dict(search=True,recommendations=False)
  search59=next(n for n in sp['nm_settings']if n['nm_id']==REMOVE);assert search59['bids_kopecks']['search']==28
  nm527=next(n for n in cp['nm_settings']if n['nm_id']==LOWER);assert nm527['bids_kopecks']['recommendations']in(36,28)
  quote=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',{'advert_id':CID,'nm_ids':[LOWER],'payment_type':'cpc','placement_types':['recommendation']})
  bids=[b['value']for row in quote['bids']if row['nm_id']==LOWER for b in row['bids']if b['type']=='recommendation'and b['currency']=='CNY']
  assert len(bids)==1 and 0<bids[0]<=28
  wanted={n['nm_id']for n in cp['nm_settings']}|{LOWER,REMOVE};pr=prices(wanted)
  assert pr[str(LOWER)]['vendorCode']=='527-NoelBag-coffee'and pr[str(REMOVE)]['vendorCode']=='59-NoelBag-grey'
  budget=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':[CID,SEARCH]})
  e.update(before=before,prices_before=pr,budgets_before=budget,minima=quote,search59_before=search59,already_done=dict(bid=nm527['bids_kopecks']['recommendations']==28,excluded=not any(n['nm_id']==REMOVE for n in cp['nm_settings'])),preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices(wanted)==pr,'Concurrent state/price change'
  expected=copy.deepcopy(cs)
  if nm527['bids_kopecks']['recommendations']!=28:
   next(n for n in expected[str(CID)]['nm_settings']if n['nm_id']==LOWER)['bids_kopecks']['recommendations']=28
   k,j=txn('lower527','/api/advert/v1/bids',{'bids':[{'advert_id':CID,'nm_bids':[{'nm_id':LOWER,'bid_kopecks':28,'placement':'recommendations'}]}]})
   cs=verify(expected);done(k,j,cs[str(CID)])
  if any(n['nm_id']==REMOVE for n in cs[str(CID)]['nm_settings']):
   expected[str(CID)]['nm_settings']=[n for n in expected[str(CID)]['nm_settings']if n['nm_id']!=REMOVE]
   k,j=txn('remove59','/adv/v0/auction/nms',{'nms':[{'advert_id':CID,'nms':{'add':[],'delete':[REMOVE]}}]})
   cs=verify(expected);done(k,j,cs[str(CID)])
  final=states(ids);pa=prices(wanted);assert same(final,expected)and pa==pr
  assert next(n for n in final[str(SEARCH)]['nm_settings']if n['nm_id']==REMOVE)==search59
  assert not any(n['nm_id']==REMOVE for n in final[str(CID)]['nm_settings'])
  assert next(n for n in final[str(CID)]['nm_settings']if n['nm_id']==LOWER)['bids_kopecks']['recommendations']==28
  key=ROOT+':campaign:'+str(CID);c.put(key,dict(status='verified',before=before[str(CID)],after=final[str(CID)],verified_at=stamp(),execution_key=ROOT+':execution'))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=key;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=final[str(CID)],search_after=final[str(SEARCH)],prices_after=pa,prices_unchanged=True,other_campaigns_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status='verified',wb_writes=e['wb_writes'],members=len(final[str(CID)]['nm_settings']),search59_unchanged=True,telegram_calls=0)))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
