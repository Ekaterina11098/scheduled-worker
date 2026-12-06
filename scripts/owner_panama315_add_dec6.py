"""Owner: add coffee3 and cream15 to41325622 at11; no prices/funding/TG."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_panama315_add:2026-12-06:v1'
CID=41325622
SPECS=[(1535337771,'3-FurPanama-coffee'),(1535337778,'15-FurPanama-cream')]
def member(c,nm):return next((n for n in c['nm_settings']if n['nm_id']==nm),None)
def same(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized']is True and a['telegram_forbidden']is True and a['target_minor']==11 and a['campaign_id']==CID and a['specs']==[list(s)for s in SPECS]
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution: no blind replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,funding_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False;last_quote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and p in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/adv/v3/fullstats')or m=='POST'and p in('/api/advert/v2/budget','/api/advert/v1/bids/min'))
  read=read or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2126188'
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or ms or read or write,'Transport outside two additions'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  nonlocal last_quote
  if path=='/api/advert/v1/bids/min':
   time.sleep(max(0,13-(time.monotonic()-last_quote)));last_quote=time.monotonic()
  else:time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if permit or attempt==2:raise ValueError('WB unavailable; do not replay writes')from None
    time.sleep(3);continue
   if r.status_code==429 and not permit and attempt<2:
    time.sleep(min(max(int(r.headers.get('X-Ratelimit-Retry',30)),15),60));continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def ad(path,method='GET',body=None,params=None):return api('advert-api.wildberries.ru',path,method,body,params)
 def save():c.put(ROOT+':execution',e)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in ad('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def prices():
  rows=[]
  for off in range(0,5000,1000):
   j=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off});assert not j.get('error');p=j['data']['listGoods'];rows+=p
   if len(p)<1000:break
  else:raise ValueError('Incomplete catalogue')
  assert all(r['currencyIsoCode4217']=='CNY'for r in rows);return {str(r['nmID']):r for r in rows}
 def budgets():return ad('/api/advert/v2/budget','POST',{'advertIds':[CID]})
 def quote(nms):
  j=ad('/api/advert/v1/bids/min','POST',{'advert_id':CID,'nm_ids':nms,'payment_type':'cpc','placement_types':['search']});out={}
  for row in j['bids']:
   vs=[b['value']for b in row['bids']if b['type']=='search'and b['currency']=='CNY']
   if len(vs)==1:out[row['nm_id']]=vs[0]
  return out
 def verify(expected):
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   actual=states(ids)
   if same(actual,expected):return actual
  raise ValueError('WB readback mismatch; no repeated write')
 def txn(label,path,body):
  nonlocal permit
  authority();k=ROOT+':step:'+label;j=dict(status='submitting',submitted_at=stamp(),path=path,request=body);assert c.create(k,j)
  e['steps'][label]=k;e['status']='applying';e['wb_writes']+=1;save();permit=('advert-api.wildberries.ru','PATCH',path,body,None)
  try:
   response=ad(path,'PATCH',body);j.update(status='accepted',response=response);c.put(k,j);return k,j
  except Exception as ex:
   j.update(status='uncertain',reason=type(ex).__name__);c.put(k,j);raise
  finally:permit=None
 def done(k,j,after):j.update(status='verified',after=after,verified_at=stamp());c.put(k,j)
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other advertising transaction busy'
  inv=ad('/adv/v1/promotion/count');ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|{CID})
  cs=states(ids);before=copy.deepcopy(cs);cp=cs[str(CID)]
  assert cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=True,recommendations=False)
  pr=prices();bb=budgets();pending=[];already=[]
  for nm,art in SPECS:
   assert pr[str(nm)]['vendorCode']==art
   n=member(cp,nm)
   if n:assert n['bids_kopecks']['search']==11;already.append(nm)
   else:pending.append(nm)
  native=read_stock([s[1]for s in SPECS],'msk');assert native['coverage_complete']and native['cost_currency']=='CNY';st={r['article']:r for r in native['rows']}
  chars=sorted({s['sizeID']for nm,art in SPECS for s in pr[str(nm)]['sizes']})
  pub=api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':chars});amounts={r['chrtId']:r['amount']for r in pub['stocks']}
  sr=c.req('GET',{'cache_key':'eq.china_agent:advertising_source:2026-12-06:v2','select':'models:payload->full_growth_inputs->economics->rows'})
  assert len(sr)==1;old=sr[0]['models'];models={}
  for nm,art in SPECS:
   model=old[str(nm)];ps={s['discountedPrice']for s in pr[str(nm)]['sizes']};assert len(ps)==1;price=next(iter(ps));q=model['buyout'];cost=st[art]['price']/100;log=model['logistics_cny']
   margin=q*(price*(1-(model['commission_pct']+model['tax_pct']+model['payment_reserve_pct'])/100)-cost)-log
   stock=sum(amounts.get(s['sizeID'],0)for s in pr[str(nm)]['sizes'])
   assert price>0 and cost>0 and q>0 and st[art]['stock']-st[art]['reserve']>0 and stock>0 and margin>0,'Availability or pre-ad economics failed'
   models[str(nm)]=dict(article=art,price=price,cogs=cost,buyout=q,buyout_sample=model['sample_size'],published=stock,stock_free=st[art]['stock']-st[art]['reserve'],margin_before_ads=margin,profit_at5pct=margin-price*.05,breakeven_drr_pct=margin/price*100,logistics_source=model.get('logistics_source'),preliminary=True,disclosed_thin_or_negative_at5=True)
  stats=ad('/adv/v3/fullstats',params={'ids':str(CID),'beginDate':'2026-12-03','endDate':'2026-12-06'})
  peer=next(n for n in cp['nm_settings']if n['subject']['id']==255 and n['bids_kopecks']['search']==11)['nm_id']
  assert 0<quote([peer]).get(peer,999999)<=11
  e.update(before=before,prices_before=pr,budgets_before=bb,pending=pending,already_done=already,native_stock=native,published_stock=pub,models=models,statistics=stats,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state/price change'
  blocked=[]
  if pending:
   k,j=txn('add','/adv/v0/auction/nms',{'nms':[{'advert_id':CID,'nms':{'add':pending,'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if all(member(actual[str(CID)],nm)for nm in pending):break
   assert all(member(actual[str(CID)],nm)for nm in pending)
   check=copy.deepcopy(actual);check[str(CID)]['nm_settings']=[n for n in check[str(CID)]['nm_settings']if n['nm_id']not in pending]
   assert same(check,cs),'Other state changed';cs=actual;done(k,j,cs[str(CID)])
   minima=quote(pending);e['minima_after_add']=minima;save()
   blocked=[nm for nm in pending if not 0<minima.get(nm,999999)<=11]
   if blocked:
    expected=copy.deepcopy(cs);expected[str(CID)]['nm_settings']=[n for n in expected[str(CID)]['nm_settings']if n['nm_id']not in blocked]
    k,j=txn('rollback_unavailable_minimum','/adv/v0/auction/nms',{'nms':[{'advert_id':CID,'nms':{'add':[],'delete':blocked}}]});cs=verify(expected);done(k,j,cs[str(CID)])
   setb=[nm for nm in pending if nm not in blocked and member(cs[str(CID)],nm)['bids_kopecks']['search']!=11]
   if setb:
    expected=copy.deepcopy(cs)
    for nm in setb:member(expected[str(CID)],nm)['bids_kopecks']['search']=11
    k,j=txn('bids','/api/advert/v1/bids',{'bids':[{'advert_id':CID,'nm_bids':[{'nm_id':nm,'bid_kopecks':11,'placement':'search'}for nm in setb]}]});cs=verify(expected);done(k,j,cs[str(CID)])
  final=states(ids);assert same(final,cs)
  pa=prices();assert pa==pr
  # Only additions of approved nms; every old member/settings/other campaign must match.
  restored=copy.deepcopy(final);restored[str(CID)]['nm_settings']=[n for n in restored[str(CID)]['nm_settings']if n['nm_id']not in pending]
  assert same(restored,before)
  for nm,art in SPECS:
   if nm not in blocked:assert member(final[str(CID)],nm)['bids_kopecks']['search']==11
  rk=ROOT+':campaign:'+str(CID);c.put(rk,dict(status='verified',before=before[str(CID)],after=final[str(CID)],execution_key=ROOT+':execution',verified_at=stamp()))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=rk;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='partial'if blocked else'verified',after=final[str(CID)],added=[nm for nm in pending if nm not in blocked],blocked=blocked,prices_unchanged=True,other_campaigns_and_bids_unchanged=True,budgets_after=budgets(),verified_at=stamp());save()
  print(json.dumps({k:e[k]for k in('status','added','already_done','blocked','wb_writes','funding_writes','price_writes','telegram_calls')}))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
