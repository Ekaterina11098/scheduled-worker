"""One exact private owner package; no prices, stock, starts or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_growth3:2026-12-07:v1'
def member(cp,nm):return next((n for n in cp['nm_settings']if n['nm_id']==nm),None)
def same(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 assert a
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized']is True and a['telegram_forbidden']is True
  assert a['price_changes']is False and a['stock_changes']is False and a['other_changes']is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution: no replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},items=[],wb_writes=0,telegram_calls=0,price_writes=0,stock_writes=0,funding_writes=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False;last_quote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and p in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/api/advert/v1/config','/adv/v1/balance','/adv/v3/fullstats')or m=='POST'and p in('/api/advert/v2/budget','/api/advert/v1/bids/min'))
  read=read or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter' or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or ms or read or write,'Transport outside approved scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  nonlocal last_quote
  if path=='/api/advert/v1/bids/min':
   time.sleep(max(0,13-(time.monotonic()-last_quote)));last_quote=time.monotonic()
  else:time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55),allow_redirects=False)
   except requests.RequestException:
    if permit or attempt==2:raise ValueError('WB unavailable; do not replay writes')from None
    time.sleep(3);continue
   if r.status_code==429 and not permit and attempt<2:
    time.sleep(min(max(int(r.headers.get('X-Ratelimit-Retry',30)),15),60));continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def ad(path,method='GET',body=None,params=None):return api('advert-api.wildberries.ru',path,method,body,params)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in ad('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def budgets(ids):
  rows=ad('/api/advert/v2/budget','POST',{'advertIds':ids})['adverts'];assert {r['advertId']for r in rows}==set(ids)and all(r.get('currency')=='CNY' or r['total']==0 and r.get('currency')in('',None)for r in rows)
  return {str(r['advertId']):r['total']for r in rows}
 def prices():
  rows=[]
  for off in range(0,5000,1000):
   j=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off});assert not j.get('error');p=j['data']['listGoods'];rows+=p
   if len(p)<1000:break
  else:raise ValueError('Incomplete price catalogue')
  assert all(r['currencyIsoCode4217']=='CNY'for r in rows)
  return {str(r['nmID']):r for r in rows}
 def quote(cid,nms,zone):
  typ='recommendation'if zone=='recommendations'else'search'
  j=ad('/api/advert/v1/bids/min','POST',{'advert_id':cid,'nm_ids':nms,'payment_type':'cpc','placement_types':[typ]})
  out={}
  for n in j['bids']:
   vs=[b['value']for b in n['bids']if b['type']==typ and b['currency']=='CNY']
   if len(vs)==1:out[n['nm_id']]=vs[0]
  return out
 def verify(expected):
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   actual=states(list(map(int,expected)))
   if same(actual,expected):return actual
  raise ValueError('WB readback mismatch; no repeated write')
 def txn(label,path,method,body=None,params=None):
  nonlocal permit
  authority();key=ROOT+':step:'+label
  j=dict(status='submitting',submitted_at=stamp(),path=path,method=method,request=body,params=params)
  assert c.create(key,j),'Step previously submitted'
  e['steps'][label]=key;save();permit=('advert-api.wildberries.ru',method,path,body,params)
  try:
   e['wb_writes']+=1
   if label.startswith('fund:'):e['funding_writes']+=1
   save();res=ad(path,method,body,params);j.update(status='accepted',response=res);c.put(key,j);return key,j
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
  cid,nm,zone,old,target=a['bid'];art=a['article']
  inv=ad('/adv/v1/promotion/count')
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|{cid})
  before=states(ids);pr=prices();bal=budgets([cid]);cp=before[str(cid)]
  assert cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['status']==9 and cp['settings']['placements'][zone]
  m=member(cp,nm);assert m and m['bids_kopecks'][zone]in(old,target),'Unexpected current bid'
  g=pr[str(nm)];assert g['vendorCode']==art
  ps={v['discountedPrice']for v in g['sizes']};assert len(ps)==1
  price=next(iter(ps));assert price>0
  minimum=quote(cid,[nm],zone);assert 0<minimum.get(nm,999999)<=target
  ms=read_stock([art],'msk');assert ms['coverage_complete']and ms['cost_currency']=='CNY'
  r=next(r for r in ms['rows']if r['article']==art)
  assert r['price']>0 and r['stock']-r['reserve']>0
  source=c.get(a['source_key']);base=source['full_growth_inputs']['economics']['rows'][str(nm)]
  assert source['status']=='complete'and base['buyout']>0 and base['period_to']>=a['economics_to']
  q=base['buyout'];cost=r['price']/100
  before_ads=q*(price*(1-(base['commission_pct']+base['tax_pct']+base['payment_reserve_pct'])/100)-cost)-base['logistics_cny']
  assert before_ads-price*.05>0,'Current model not positive at target DRR'
  chars=[v['sizeID']for v in g['sizes']];assert chars
  posted={}
  for wh in a['warehouses']:
   posted[str(wh)]=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
  assert sum(v.get('amount',0)for rows in posted.values()for v in rows.get('stocks',[]))>0,'No published stock'
  e.update(before=before,prices_before=pr,budget_before=bal,minimum=minimum,native_stock=ms,published_stock=posted,model=dict(price=price,cogs=cost,buyout=q,margin_before_ads=before_ads,margin_at_drr5=before_ads-price*.05,basis='Preliminary historical buyout/logistics model; future test DRR not guaranteed'),preflight_completed_at=stamp());save()
  assert same(states(ids),before)and prices()==pr,'State changed during checks'
  expected=copy.deepcopy(before);member(expected[str(cid)],nm)['bids_kopecks'][zone]=target
  if m['bids_kopecks'][zone]==target:
   e['already_done']=True;actual=before
  else:
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':target,'placement':'search'}]}]}
   k,j=txn('bid','/api/advert/v1/bids','PATCH',body)
   actual=verify(expected);done(k,j,actual[str(cid)])
  afterprices=prices();assert afterprices==pr,'Prices changed externally'
  after=verify(expected)
  e.update(status='verified',after=after,prices_unchanged=True,other_campaigns_unchanged=same({k:v for k,v in before.items()if k!=str(cid)},{k:v for k,v in after.items()if k!=str(cid)}),budget_after=budgets([cid]),verified_at=stamp(),funding_writes=0);save()
  receipt=ROOT+':campaign:'+str(cid)
  c.put(receipt,dict(status='verified',before=before[str(cid)],after=after[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'))
  registry=c.get('china_agent:verified_campaign_state:v1')or{};registry[str(cid)]=receipt;c.put('china_agent:verified_campaign_state:v1',registry)
  print('Owner single restoration completed; private receipt saved')
 except Exception as ex:
  e.update(status='needs_readback'if e['wb_writes']else'blocked_before_write',reason=str(ex)[:250],stopped_at=stamp());save()
  raise RuntimeError('Owner restoration stopped; inspect private receipt before any recovery')from None
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main(
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other transaction busy'
  bids=a['bids'];add=a['add'];cid=add['cid'];nmadd=add['nm'];target=add['target']
  scope={r[0]for r in bids}|{cid}
  inv=ad('/adv/v1/promotion/count')
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|scope)
  before=states(ids);cs=copy.deepcopy(before);pr=prices();bal=budgets(list(scope))
  assert all(cs[str(c)]['currency']=='CNY'and cs[str(c)]['status']==9 and cs[str(c)]['settings']['payment_type']=='cpc'and cs[str(c)]['settings']['placements']['recommendations'] for c in scope)
  identities=a['identities'];nms={int(n)for n in identities}
  for n,art in identities.items():assert pr[n]['vendorCode']==art
  pending=[]
  for bid_c,n,z,old,new in bids:
   m=member(cs[str(bid_c)],n);assert m and m['bids_kopecks'][z]in(old,new),'Unexpected bid'
   if m['bids_kopecks'][z]!=new:pending.append((bid_c,n,z,new))
  if pending:
   mins=quote(40933588,[r[1]for r in pending],'recommendations')
   assert all(0<mins.get(r[1],999999)<=r[3]for r in pending)
  existing=member(cs[str(cid)],nmadd)
  if existing:assert existing['bids_kopecks']['recommendations']==target
  else:
   assert len(cs[str(cid)]['nm_settings'])<50
   assert not any(member(v,nmadd)for v in cs.values()if v['status']==9),'Already active elsewhere'
   peer=next(n['nm_id']for n in cs[str(cid)]['nm_settings']if n['bids_kopecks']['recommendations']==target)
   assert 0<quote(cid,[peer],'recommendations').get(peer,999999)<=target
  source=c.get(a['source_key']);assert source['status']=='complete'
  ms=read_stock(list(identities.values()),'msk');assert ms['coverage_complete']and ms['cost_currency']=='CNY'
  sm={r['article']:r for r in ms['rows']};models={}
  for n in nms:
   g=pr[str(n)];ps={v['discountedPrice']for v in g['sizes']};assert len(ps)==1
   price=next(iter(ps));r=sm[g['vendorCode']];base=source['full_growth_inputs']['economics']['rows'][str(n)]
   assert price>0 and r['price']>0 and r['stock']-r['reserve']>0 and base['buyout']>0 and base['period_to']>='2026-12-06'
   q=base['buyout'];cost=r['price']/100
   profit=q*(price*(1-(base['commission_pct']+base['tax_pct']+base['payment_reserve_pct'])/100)-cost)-base['logistics_cny']-.05*price
   assert profit>0,'Current model not positive at5pct: '+str(n)
   models[str(n)]=dict(price=price,cogs=cost,buyout=q,profit_at_drr5=profit,preliminary=True)
  chars=[v['sizeID']for n in nms for v in pr[str(n)]['sizes']]
  posted={}
  for wh in(2126188,2373413):posted[str(wh)]=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
  for n in nms:
   ch={v['sizeID']for v in pr[str(n)]['sizes']}
   assert sum(x['amount']for rows in posted.values()for x in rows['stocks']if x['chrtId']in ch)>0,'No published stock'
  e.update(before=before,prices_before=pr,budgets_before=bal,models=models,native_stock=ms,published_stock=posted,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state changed'
  if pending:
   expected=copy.deepcopy(cs)
   for bid_c,n,z,t in pending:member(expected[str(bid_c)],n)['bids_kopecks'][z]=t
   req={'bids':[{'advert_id':40933588,'nm_bids':[{'nm_id':n,'bid_kopecks':t,'placement':z}for c,n,z,t in pending]}]}
   k,j=txn('bids','/api/advert/v1/bids','PATCH',req);cs=verify(expected);done(k,j,cs['40933588'])
  e['items']=[dict(kind='bid',cid=r[0],nm=r[1],target=r[4],status='verified')for r in bids];save()
  if not existing:
   assert same(states(ids),cs)
   k,j=txn('addition','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':cid,'nms':{'add':[nmadd],'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if member(actual[str(cid)],nmadd):break
   assert member(actual[str(cid)],nmadd),'Addition not readback'
   check=copy.deepcopy(actual);check[str(cid)]['nm_settings']=[n for n in check[str(cid)]['nm_settings']if n['nm_id']!=nmadd]
   assert same(check,cs),'Unrelated state changed'
   cs=actual;done(k,j,cs[str(cid)])
  exact=quote(cid,[nmadd],'recommendations').get(nmadd,999999)
  if not 0<exact<=target:
   if not existing:
    expected=copy.deepcopy(cs);expected[str(cid)]['nm_settings']=[n for n in expected[str(cid)]['nm_settings']if n['nm_id']!=nmadd]
    k,j=txn('addition_rollback','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':cid,'nms':{'add':[],'delete':[nmadd]}}]});cs=verify(expected);done(k,j,cs[str(cid)])
   raise ValueError('Exact minimum above approved target')
  if member(cs[str(cid)],nmadd)['bids_kopecks']['recommendations']!=target:
   assert not existing
   expected=copy.deepcopy(cs);member(expected[str(cid)],nmadd)['bids_kopecks']['recommendations']=target
   k,j=txn('addition_bid','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nmadd,'bid_kopecks':target,'placement':'recommendations'}]}]});cs=verify(expected);done(k,j,cs[str(cid)])
  e['items'].append(dict(kind='add',cid=cid,nm=nmadd,target=target,status='verified'))
  final=verify(cs);assert prices()==pr
  registry=c.get('china_agent:verified_campaign_state:v1')or{}
  for c_id in scope:
   key=ROOT+':campaign:'+str(c_id);c.put(key,dict(status='verified',before=before[str(c_id)],after=final[str(c_id)],verified_at=stamp(),execution_key=ROOT+':execution'));registry[str(c_id)]=key
  c.put('china_agent:verified_campaign_state:v1',registry)
  e.update(status='verified',after=final,prices_unchanged=True,other_campaigns_unchanged=True,budgets_after=budgets(list(scope)),exact_add_minimum=exact,verified_at=stamp());save()
  print('Verified private receipt saved')
 except Exception as ex:
  e.update(status='needs_readback'if e['wb_writes']else'blocked_before_write',reason=str(ex)[:250],stopped_at=stamp());save()
  raise RuntimeError('Stopped inspect private receipt never replay writes')from None
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
