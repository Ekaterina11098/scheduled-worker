"""Exact owner-authorized four-SKU restart. No price/stock/other campaign/TG changes."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_bags2_four_apply:2026-12-05:v1'
SOURCE='china_agent:owner_bags2_four_review:2026-12-05:v1:collection'
CID=41055480
KEEP={1473243908,1473243897,1473245499,1473245002}
def main():
 c=Cache();a=c.get(ROOT+':approval');source=c.get(SOURCE)
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized'] and a['campaign_id']==CID and set(a['keep_nm_ids'])==KEEP
  assert a['target_bid_minor']==28 and a['deposit_cny']==100 and a['resume'] is True and a['telegram_send'] is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; no write replay');return
 assert source['status']=='complete'
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,telegram_calls=0,price_writes=0,stock_writes=0,moysklad_writes=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/') and (p.endswith('/telegram_api_cache') and m in('GET','POST','PATCH') or m=='GET' and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='api.moysklad.ru' and m=='GET' or u.hostname=='advert-api.wildberries.ru' and (m=='GET' and p in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v1/balance','/api/advert/v4/fullstats') or m=='POST' and p in('/api/advert/v1/bids/min','/api/advert/v2/budget')) or u.hostname=='discounts-prices-api.wildberries.ru' and m=='GET' and p=='/api/v2/list/goods/filter' or u.hostname=='marketplace-api.wildberries.ru' and m=='POST' and p=='/api/v3/stocks/2126188'
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside approved scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('WB transport unavailable; no write replay') from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json() if r.content else None
 def save():c.put(ROOT+':execution',e)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(l,r):return {k:projection(v)for k,v in l.items()}=={k:projection(v)for k,v in r.items()}
 def prices(wanted):
  p=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':0})
  assert not p.get('error')
  rows=p['data']['listGoods'];assert len(rows)<1000
  out={str(x['nmID']):x for x in rows if x['nmID']in wanted}
  assert set(out)==set(map(str,wanted));return out
 def cash():
  rows=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':[CID]})['adverts']
  assert len(rows)==1 and rows[0]['currency']=='CNY';return rows[0]['total']
 def verify(expected):
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   actual=states(list(map(int,expected)))
   if same(actual,expected):return actual
  raise ValueError('Readback mismatch; no repeated write')
 def txn(label,path,method,body=None,params=None):
  nonlocal permit
  authority();key=ROOT+':step:'+label
  j=dict(status='submitting',created_at=stamp(),path=path,method=method,request=body,params=params)
  assert c.create(key,j),'Step submitted previously; no replay'
  e['steps'][label]=key;save()
  permit=('advert-api.wildberries.ru',method,path,body,params)
  try:
   e['wb_writes']+=1;save()
   result=api('advert-api.wildberries.ru',path,method,body,params)
   j.update(status='accepted',response=result);c.put(key,j)
   return key,j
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
  listing=api('advert-api.wildberries.ru','/adv/v1/promotion/count')
  ids=sorted({n['advertId']for g in listing['adverts']if g['status']in(4,9,11)for n in g['advert_list']}|{CID})
  cs=states(ids);before=copy.deepcopy(cs);cp=cs[str(CID)]
  old=source['data']['campaign']['data']['adverts'][0]
  assert cp['currency']=='CNY' and cp['settings']['payment_type']=='cpc' and cp['settings']['placements']==dict(search=False,recommendations=True)
  assert cp['status']in(9,11) and cp['restrictions']['can_change_nms']
  oldmap={n['nm_id']:n for n in old['nm_settings']};curmap={n['nm_id']:n for n in cp['nm_settings']}
  assert KEEP<=set(curmap) and set(curmap)<=set(oldmap),'Unexpected composition change'
  assert set(oldmap)-set(curmap)<={1473243444},'Unexpected removed member'
  for nm,n in curmap.items():
   assert n==oldmap[nm] or nm==1473243897 and n['bids_kopecks']['recommendations']==28,'Unexpected bid change'
  wanted=set(oldmap);pr=prices(wanted)
  oldpr={x['nmID']:x for x in source['data']['prices']['data']}
  for nm in KEEP:assert pr[str(nm)]==oldpr[nm],'Approved price changed'
  native=read_stock([pr[str(nm)]['vendorCode']for nm in sorted(KEEP)],'msk')
  assert native['coverage_complete'] and native['cost_currency']=='CNY'
  sr={r['article']:r for r in native['rows']}
  chars=[s['sizeID']for nm in KEEP for s in pr[str(nm)]['sizes']]
  published=api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':chars})
  assert {x['chrtId']for x in published['stocks']}==set(chars)
  amounts={nm:sum(x['amount']for x in published['stocks']if x['chrtId']in[s['sizeID']for s in pr[str(nm)]['sizes']])for nm in KEEP}
  models={}
  for b in a['economics_basis']:
   nm=b['nm'];p=pr[str(nm)];st=sr[b['article']]
   assert p['vendorCode']==b['article'] and all(s['discountedPrice']==b['expected_price']for s in p['sizes'])
   assert st['stock']-st['reserve']>0 and amounts[nm]>0 and st['price']>0
   margin=b['q']*(b['expected_price']*(1-(b['commission']+b['tax']+b['payment'])/100)-st['price']/100)-b['logistics']-b['handling']
   assert margin>b['expected_price']*.05,'Current economics no longer supports5percent'
   models[str(nm)]=dict(margin_before_ads=margin,after5=margin-b['expected_price']*.05,source_basis=b,preliminary=True)
  q=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',{'advert_id':CID,'nm_ids':sorted(KEEP),'payment_type':'cpc','placement_types':['recommendation']})
  minimum={r['nm_id']:next(b['value']for b in r['bids']if b['type']=='recommendation'and b['currency']=='CNY')for r in q['bids']}
  assert set(minimum)==KEEP and all(0<x<=28 for x in minimum.values())
  balance=cash();assert balance>=0
  wallet=api('advert-api.wildberries.ru','/adv/v1/balance');assert wallet['currency']=='CNY'
  if balance==0:assert max(wallet.get('balance',0),wallet.get('net',0))>=100,'Insufficient single-source funds'
  removed=sorted(set(curmap)-KEEP)
  coverage=[dict(nm=nm,article=pr[str(nm)]['vendorCode'],active_campaigns=[int(cid)for cid,cc in cs.items()if int(cid)!=CID and cc['status']==9 and any(x['nm_id']==nm for x in cc['nm_settings'])],paused_campaigns=[int(cid)for cid,cc in cs.items()if int(cid)!=CID and cc['status']==11 and any(x['nm_id']==nm for x in cc['nm_settings'])])for nm in sorted(set(oldmap)-KEEP)]
  e.update(before=before,prices_before=pr,native_stock=native,published_stock=published,economics=models,minima=q,budget_before=balance,remove_now=removed,already_removed=sorted(set(oldmap)-set(curmap)),removed_coverage=coverage,preflight_completed_at=stamp());save()
  assert same(states(ids),cs) and prices(wanted)==pr,'Concurrent state/price change'
  expected=copy.deepcopy(cs)
  if removed:
   expected[str(CID)]['nm_settings']=[n for n in cp['nm_settings']if n['nm_id']in KEEP]
   k,j=txn('remove','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':CID,'nms':{'add':[],'delete':removed}}]})
   cs=verify(expected);done(k,j,cs[str(CID)])
  updates=[]
  for n in expected[str(CID)]['nm_settings']:
   if n['bids_kopecks']['recommendations']!=28:
    assert n['nm_id']==1473243897
    updates.append({'nm_id':n['nm_id'],'bid_kopecks':28,'placement':'recommendations'})
    n['bids_kopecks']['recommendations']=28
  if updates:
   k,j=txn('bid','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':CID,'nm_bids':updates}]})
   cs=verify(expected);done(k,j,cs[str(CID)])
  budget_now=cash()
  if budget_now==0:
   wallet=api('advert-api.wildberries.ru','/adv/v1/balance')
   source_type=0 if wallet.get('balance',0)>=100 else 1 if wallet.get('net',0)>=100 else None
   assert source_type is not None
   k,j=txn('deposit100','/adv/v1/budget/deposit','POST',{'sum':100,'type':source_type},{'id':CID})
   for delay in(1,3,5,8):
    time.sleep(delay);after_budget=cash()
    if 99<=after_budget<=100:break
   else:raise ValueError('Deposit readback uncertain; never repeat')
   done(k,j,dict(balance=after_budget));e['funded_cny']=100;save()
  else:
   assert budget_now>=33.36,'Balance changed; no blind duplicate deposit'
   e['funded_cny']=0;e['funding_skipped']='Existing positive reserve; avoid duplicate funding';save()
  latest=states(ids);auto_expected=copy.deepcopy(cs)
  assert latest[str(CID)]['status']in(9,11)
  auto_expected[str(CID)]['status']=latest[str(CID)]['status']
  assert same(latest,auto_expected),'Concurrent settings change after funding'
  cs=latest;expected=copy.deepcopy(cs)
  if cs[str(CID)]['status']==11:
   expected[str(CID)]['status']=9
   k,j=txn('start','/adv/v0/start','GET',params={'id':CID})
   cs=verify(expected);done(k,j,cs[str(CID)])
  final=states(ids);pa=prices(wanted)
  assert same(final,expected) and pa==pr,'Other settings/prices changed'
  budget_after=cash()
  assert final[str(CID)]['status']==9 and {n['nm_id']for n in final[str(CID)]['nm_settings']}==KEEP
  for x in coverage:x['active_campaigns_after']=[int(cid)for cid,cc in final.items()if cc['status']==9 and any(n['nm_id']==x['nm']for n in cc['nm_settings'])]
  key=ROOT+':campaign:'+str(CID);c.put(key,dict(status='verified',before=before[str(CID)],after=final[str(CID)],execution_key=ROOT+':execution',verified_at=stamp()))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=key;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=final[str(CID)],budget_after=budget_after,removed_coverage=coverage,other_campaigns_and_prices_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status='verified',removed_now=len(removed),removed_including253=len(coverage),without_active_ad=sum(not x['active_campaigns_after']for x in coverage),wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
