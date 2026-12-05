"""Exact owner-authorized two campaign restart/merge and archive source. No funding/prices/TG."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
ROOT='china_agent:owner_maya11_merge:2026-12-06:v1'
SOURCE='china_agent:owner_paused3_review:2026-12-05:v1:collection'
SEARCH=41332083
REC=42088552
ARCH=42404474
KS={1473244992,1473246056,1473242581,1473245007}
KR={2245828178,2245828151,2245828175,2245828190,2245828159,2245828209,2361543194,2361543691,2361543016,2361543301,2361543362}
NEW={2361543194,2361543691,2361543016,2361543301,2361543362}
def main():
 c=Cache();a=c.get(ROOT+':approval');src=c.get(SOURCE)
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized'] and a['search_campaign']==SEARCH and a['rec_campaign']==REC and a['archive_campaign']==ARCH
  assert set(a['keep_search'])==KS and set(a['keep_rec'])==KR and a['bid_minor']==28 and a['rec_name']=='Новые сумки Китай' and set(a['resume'])=={SEARCH,REC}
  assert a['funding']is False and a['price_changes']is False and a['telegram_send']is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; no write replay');return
 assert src and all(k in src['data']for k in('campaigns','prices','v4'))
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,funding_writes=0,price_writes=0,stock_writes=0,moysklad_writes=0,telegram_calls=0,analytics_refresh=False)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/adv/v1/promotion/count','/api/advert/v2/adverts')or m=='POST'and p in('/api/advert/v2/budget','/api/advert/v1/bids/min'))
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside approved scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://advert-api.wildberries.ru'+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('WB transport unavailable; no write replay')from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def save():c.put(ROOT+':execution',e)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(l,r):return {k:projection(v)for k,v in l.items()}=={k:projection(v)for k,v in r.items()}
 def verify(expected):
  for delay in(0,2,4,8,12):
   if delay:time.sleep(delay)
   actual=states(list(map(int,expected)))
   if same(actual,expected):return actual
  raise ValueError('Readback mismatch; no repeated write')
 def txn(label,path,method,body=None,params=None):
  nonlocal permit
  authority();key=ROOT+':step:'+label
  j=dict(status='submitting',created_at=stamp(),path=path,method=method,request=body,params=params)
  assert c.create(key,j),'Step submitted previously; no replay'
  e['steps'][label]=key;save();permit=('advert-api.wildberries.ru',method,path,body,params)
  try:
   e['wb_writes']+=1;save();result=api(path,method,body,params)
   j.update(status='accepted',response=result);c.put(key,j);return key,j
  except Exception as ex:
   j.update(status='uncertain',reason=str(ex)[:180]);c.put(key,j);raise
  finally:permit=None
 def done(k,j,after):j.update(status='verified',after=after,verified_at=stamp());c.put(k,j)
 def quote(cid,nms,typ):
  raw=api('/api/advert/v1/bids/min','POST',{'advert_id':cid,'nm_ids':sorted(nms),'payment_type':'cpc','placement_types':[typ]})
  q={r['nm_id']:next(b['value']for b in r['bids']if b['type']==typ and b['currency']=='CNY')for r in raw['bids']}
  assert set(q)==set(nms)and all(0<v<=28 for v in q.values()),'Minimum exceeds approved28'
  return raw
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other advertising transaction busy'
  listing=api('/adv/v1/promotion/count')
  ids=sorted({n['advertId']for g in listing['adverts']if g['status']in(4,9,11)for n in g['advert_list']}|{SEARCH,REC,ARCH})
  cs=states(ids);before=copy.deepcopy(cs)
  old={x['id']:x for x in src['data']['campaigns']['data']['adverts']}
  for cid in(SEARCH,REC,ARCH):
   cp=cs[str(cid)];assert projection(cp)==projection(old[cid]),'Campaign changed since agreed source'
   assert cp['status']==11 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['restrictions']['can_change_nms']
  assert cs[str(SEARCH)]['settings']['placements']==dict(search=True,recommendations=False)
  assert cs[str(REC)]['settings']['placements']==dict(search=False,recommendations=True)
  assert NEW<={n['nm_id']for n in cs[str(ARCH)]['nm_settings']}
  assert KS<={n['nm_id']for n in cs[str(SEARCH)]['nm_settings']}
  budgets=api('/api/advert/v2/budget','POST',{'advertIds':[SEARCH,REC,ARCH]})
  cash={r['advertId']:r['total']for r in budgets['adverts']if r['currency']=='CNY'}
  assert cash.get(SEARCH,0)>0 and cash.get(REC,0)>0,'No existing budget; funding not authorized'
  minima={str(SEARCH):quote(SEARCH,KS,'search'),str(REC):quote(REC,KR-NEW,'recommendation'),str(ARCH):quote(ARCH,NEW,'recommendation')}
  prices={g['nmID']:g for g in src['data']['prices']['data']}
  assert all(nm in prices and prices[nm]['currencyIsoCode4217']=='CNY'for nm in KS|KR)
  e.update(before=before,budgets_before=budgets,approved_evidence_key=SOURCE,approved_prices={str(nm):prices[nm]for nm in KS|KR},minima_before=minima,preflight_completed_at=stamp());save()
  assert same(states(ids),cs),'Concurrent state change'
  expected=copy.deepcopy(cs);changes=[]
  for cid,keep in((SEARCH,KS),(REC,KR)):
   cp=expected[str(cid)];actual={n['nm_id']for n in cp['nm_settings']}
   add=sorted(keep-actual);delete=sorted(actual-keep)
   if add or delete:changes.append({'advert_id':cid,'nms':{'add':add,'delete':delete}})
   cp['nm_settings']=[n for n in cp['nm_settings']if n['nm_id']in keep]
   for nm in add:
    n=copy.deepcopy(next(n for n in expected[str(ARCH)]['nm_settings']if n['nm_id']==nm))
    n['bids_kopecks']={'search':0,'recommendations':28};cp['nm_settings'].append(n)
  if changes:
   k,j=txn('composition','/adv/v0/auction/nms','PATCH',{'nms':changes});cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in(SEARCH,REC)})
  e['target_exact_minimum_after_add']=quote(REC,KR,'recommendation');save()
  updates=[]
  for cid,zone,keep in((SEARCH,'search',KS),(REC,'recommendations',KR)):
   rows=[]
   for n in expected[str(cid)]['nm_settings']:
    assert n['nm_id']in keep
    if n['bids_kopecks'][zone]!=28:
     rows.append(dict(nm_id=n['nm_id'],bid_kopecks=28,placement=zone));n['bids_kopecks'][zone]=28
   if rows:updates.append(dict(advert_id=cid,nm_bids=rows))
  if updates:
   k,j=txn('bids','/api/advert/v1/bids','PATCH',{'bids':updates});cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in(SEARCH,REC)})
  if expected[str(REC)]['settings']['name']!=a['rec_name']:
   expected[str(REC)]['settings']['name']=a['rec_name']
   k,j=txn('rename','/adv/v0/rename','POST',{'advertId':REC,'name':a['rec_name']});cs=verify(expected);done(k,j,cs[str(REC)])
  for cid in(SEARCH,REC):
   if cs[str(cid)]['status']==11:
    expected[str(cid)]['status']=9
    k,j=txn('start_'+str(cid),'/adv/v0/start','GET',params={'id':cid});cs=verify(expected);done(k,j,cs[str(cid)])
  assert cs[str(REC)]['status']==9 and {n['nm_id']for n in cs[str(REC)]['nm_settings']}==KR
  assert all(next(n for n in cs[str(REC)]['nm_settings']if n['nm_id']==nm)['bids_kopecks']['recommendations']==28 for nm in NEW)
  search_other=cs.get('42497529');assert search_other and search_other['status']==9 and {2361542982,2361543285}<={n['nm_id']for n in search_other['nm_settings']},'366367searchcoverage missing'
  e['transfer_verified_before_archive']=dict(at=stamp(),campaign=cs[str(REC)],source_campaign=cs[str(ARCH)]);save()
  expected[str(ARCH)]['status']=7
  k,j=txn('archive_source','/adv/v0/stop','GET',params={'id':ARCH});cs=verify(expected);done(k,j,cs[str(ARCH)])
  final=states(ids);assert same(final,expected)
  budget_after=api('/api/advert/v2/budget','POST',{'advertIds':[SEARCH,REC,ARCH]})
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in(SEARCH,REC,ARCH):
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after={str(cid):final[str(cid)]for cid in(SEARCH,REC,ARCH)},budgets_after=budget_after,other_campaigns_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status='verified',wb_writes=e['wb_writes'],search_members=4,rec_members=11,archive_status=7,funding_writes=0,telegram_calls=0)))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
