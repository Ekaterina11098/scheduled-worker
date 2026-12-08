"""One exact Dec8 owner package. No funding, prices, starts, stock writes or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock

ROOT='china_agent:owner_package_dec8_api:2026-12-08:v3'
BIDS=[(40933588,1473243891,'recommendations',30,32),(40933588,1473243915,'recommendations',29,31),(40933588,1473243914,'recommendations',34,36),(40933588,1473243816,'recommendations',32,34),(40933588,1473243827,'recommendations',34,28),(41298169,1473244340,'search',28,30),(41298169,1473244358,'search',32,34),(41298169,1473243913,'search',34,28),(41967612,1473243911,'search',28,30),(41967612,1473243896,'search',32,28)]
EXCLUDES={40933588:[1473243903,1473243912],41270309:[1473246043,1473243936,1473245513,1473243913],41325622:[1535337773,1535337778],42068228:[1473243443],42497529:[2361542982]}
ADDS=[1473243893,1473243901,1473243912]
ADD_CID=41332083

def member(cp,nm):return next((r for r in cp['nm_settings']if r['nm_id']==nm),None)
def same(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}

def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 previous=c.get('china_agent:owner_package_dec8_api:2026-12-08:v1:execution')or{}
 assert previous.get('status')=='blocked'and previous.get('wb_writes')==0 and not previous.get('steps'),'Previous attempt not safely read-only'
 previous2=c.get('china_agent:owner_package_dec8_api:2026-12-08:v2:execution')or{}
 assert previous2.get('status')=='blocked'and previous2.get('wb_writes')==0 and not previous2.get('steps'),'Second attempt not safely read-only'
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized']is True and a['telegram_forbidden']is True
  assert a['bids']==[list(x)for x in BIDS]and a['exclude']=={str(k):v for k,v in EXCLUDES.items()}and a['adds']==ADDS and a['add_cid']==ADD_CID
  assert a['price_changes']is False and a['budget_changes']is False and a['other_changes']is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; no replay');return
 e=dict(status='preflight',created_at=stamp(),items=[],steps={},wb_writes=0,telegram_calls=0,price_writes=0,budget_writes=0,stock_writes=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False;last_quote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and p in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/api/advert/v1/config')or m=='POST'and p=='/api/advert/v1/bids/min')
  read=read or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter' or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or ms or read or write,'Transport outside approved scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 def api(host,path,method='GET',body=None,params=None):
  nonlocal last_quote
  if path=='/api/advert/v1/bids/min':
   time.sleep(max(0,13-(time.monotonic()-last_quote)));last_quote=time.monotonic()
  else:time.sleep(1)
  r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55),allow_redirects=False)
  if r.status_code==429:
   e['rate_limit']=dict(path=path,observed_at=stamp(),retry_after=r.headers.get('Retry-After'),wb_retry=r.headers.get('X-Ratelimit-Retry'));save()
  assert r.ok,path+' HTTP '+str(r.status_code)
  return r.json()if r.content else None
 def ad(path,method='GET',body=None,params=None):return api('advert-api.wildberries.ru',path,method,body,params)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in ad('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def prices():
  rows=[]
  for off in range(0,5000,1000):
   j=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off});assert not j.get('error');rr=j['data']['listGoods'];rows+=rr
   if len(rr)<1000:break
  else:raise ValueError('Incomplete price catalogue')
  return {str(r['nmID']):r for r in rows}
 def quote(cid,nms,zone):
  typ='recommendation'if zone=='recommendations'else'search'
  j=ad('/api/advert/v1/bids/min','POST',{'advert_id':cid,'nm_ids':nms,'payment_type':'cpc','placement_types':[typ]})
  out={}
  for r in j['bids']:
   vs=[b['value']for b in r['bids']if b['type']==typ and b['currency']=='CNY']
   if len(vs)==1:out[r['nm_id']]=vs[0]
  assert set(out)==set(nms),'Incomplete minimum quote';return out
 def verify(expected):
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   actual=states(list(map(int,expected)))
   if same(actual,expected):return actual
  raise ValueError('WB readback mismatch; no repeated write')
 def txn(label,path,body):
  nonlocal permit
  authority();k=ROOT+':step:'+label
  j=dict(status='submitting',submitted_at=stamp(),path=path,method='PATCH',request=body)
  assert c.create(k,j),'Step previously submitted';e['steps'][label]=k;save()
  permit=('advert-api.wildberries.ru','PATCH',path,body,None)
  try:
   e['wb_writes']+=1;save();j.update(status='accepted',response=ad(path,'PATCH',body));c.put(k,j);return k,j
  except Exception:
   j.update(status='uncertain',reason='Request failed; inspect live state before any recovery');c.put(k,j);raise
  finally:permit=None
 def done(k,j,after):j.update(status='verified',after=after,verified_at=stamp());c.put(k,j)
 try:
  validate_identity(c,WB());leased=c.lease(ROOT);assert leased,'Another advertising transaction busy'
  inv=ad('/adv/v1/promotion/count');scope=set(EXCLUDES)|{r[0]for r in BIDS}|{ADD_CID,42539415}
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|scope)
  cs=states(ids);before=copy.deepcopy(cs);pr=prices();cfg=ad('/api/advert/v1/config');assert cfg['currency']=='CNY'
  for cid in scope:assert cs[str(cid)]['status']==9 and cs[str(cid)]['currency']=='CNY'and cs[str(cid)]['settings']['payment_type']=='cpc'
  for nm,art in a['identities'].items():assert pr[nm]['vendorCode']==art and pr[nm]['currencyIsoCode4217']=='CNY'
  def pprice(nm):
   g=pr[str(nm)];vs={z['discountedPrice']for z in g['sizes']};assert len(vs)==1;return next(iter(vs))
  pending=[]
  for cid,nm,zone,old,target in BIDS:
   n=member(cs[str(cid)],nm);assert n and cs[str(cid)]['settings']['placements'][zone]
   assert n['bids_kopecks'][zone]in(old,target),'Unexpected current bid: '+str(nm)
   if n['bids_kopecks'][zone]==target:e['items'].append(dict(kind='bid',cid=cid,nm=nm,status='already_done'))
   else:pending.append((cid,nm,zone,target))
  e['minimums']={}
  for cid in sorted({r[0]for r in pending}):
   group=[r for r in pending if r[0]==cid];zone=group[0][2];assert all(r[2]==zone for r in group)
   mins=quote(cid,[r[1]for r in group],zone);e['minimums'][str(cid)]=mins
   assert all(0<mins[nm]<=target for _,nm,_,target in group),'Minimum above owner target'
  assert cs[str(ADD_CID)]['settings']['placements']==dict(search=True,recommendations=False)
  missing=[nm for nm in ADDS if not member(cs[str(ADD_CID)],nm)]
  assert len(cs[str(ADD_CID)]['nm_settings'])+len(missing)<=50
  for nm in ADDS:
   existing=member(cs[str(ADD_CID)],nm)
   if existing:assert existing['bids_kopecks']['search']==28
  # Exact SKU/payment/placement quote via its present campaign; no new-SKU 400 retry.
  if missing:
   assert all(member(cs['40933588'],nm)for nm in missing)
   e['addition_minimums']=quote(40933588,missing,'search');assert all(0<v<=28 for v in e['addition_minimums'].values())
  growth={nm for cid,nm,zone,old,target in BIDS if target>old}|set(missing)
  ms=read_stock([pr[str(nm)]['vendorCode']for nm in sorted(growth)],'msk');assert ms['coverage_complete']and ms['cost_currency']=='CNY'
  sm={r['article']:r for r in ms['rows']};source=c.get(a['source_key']);assert source and source['status']=='complete'
  models={}
  for nm in growth:
   r=sm[pr[str(nm)]['vendorCode']];base=source['economics']['rows'][str(nm)];assert r['price']>0 and r['stock']-r['reserve']>0
   q=base['buyout'];p=pprice(nm);cost=r['price']/100;assert 0<q<=1 and p>0
   profit=q*(p*(1-(base['commission_pct']+base['tax_pct']+base['payment_reserve_pct'])/100)-cost)-base['logistics_cny']-.05*p
   assert profit>0,'Current scenario at DRR5 failed: '+str(nm)
   models[str(nm)]=dict(article=pr[str(nm)]['vendorCode'],price=p,cogs=cost,model_buyout=q,profit_at_drr5=profit,preliminary=True)
  e.update(before=before,prices_before=pr,stock_msk=ms,growth_models=models,config=cfg,stage='availability');save()
  chars=sorted({z['sizeID']for nm in growth for z in pr[str(nm)]['sizes']});pub={}
  for wh in(2126188,2373413):
   rr=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars});pub[str(wh)]={str(x['chrtId']):x['amount']for x in rr['stocks']}
   e['published_stock']=pub;save()
   if all(any(pub[str(w)].get(str(z['sizeID']),0)>0 for w in pub for z in pr[str(nm)]['sizes'])for nm in growth):break
  assert all(any(pub[str(w)].get(str(z['sizeID']),0)>0 for w in pub for z in pr[str(nm)]['sizes'])for nm in growth),'Published stock not positive'
  # Preserve the reviewed stock-liquidation placement of 238.
  assert member(cs['42539415'],1473243443)
  e.update(before=before,prices_before=pr,stock_msk=ms,growth_models=models,published_stock=pub,config=cfg,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state/price change'
  removal={cid:[nm for nm in nms if member(cs[str(cid)],nm)]for cid,nms in EXCLUDES.items()}
  for cid,nms in EXCLUDES.items():
   for nm in nms:
    if nm not in removal[cid]:e['items'].append(dict(kind='exclude',cid=cid,nm=nm,status='already_done'))
  if any(removal.values()):
   expected=copy.deepcopy(cs)
   for cid,nms in removal.items():
    expected[str(cid)]['nm_settings']=[n for n in expected[str(cid)]['nm_settings']if n['nm_id']not in nms];assert expected[str(cid)]['nm_settings']
   body={'nms':[{'advert_id':cid,'nms':{'add':[],'delete':nms}}for cid,nms in removal.items()if nms]}
   k,j=txn('exclude','/adv/v0/auction/nms',body);cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in EXCLUDES})
   e['items'] +=[dict(kind='exclude',cid=cid,nm=nm,status='verified')for cid,nms in removal.items()for nm in nms];save()
  if pending:
   assert same(states(ids),cs);expected=copy.deepcopy(cs)
   for cid,nm,zone,target in pending:member(expected[str(cid)],nm)['bids_kopecks'][zone]=target
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':target,'placement':zone}for c2,nm,zone,target in pending if c2==cid]}for cid in sorted({r[0]for r in pending})]}
   k,j=txn('bids','/api/advert/v1/bids',body);cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in {r[0]for r in pending}})
   e['items'] +=[dict(kind='bid',cid=cid,nm=nm,target=target,status='verified')for cid,nm,zone,target in pending];save()
  if missing:
   assert same(states(ids),cs)
   k,j=txn('add','/adv/v0/auction/nms',{'nms':[{'advert_id':ADD_CID,'nms':{'add':missing,'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if all(member(actual[str(ADD_CID)],nm)for nm in missing):break
   assert all(member(actual[str(ADD_CID)],nm)for nm in missing)
   stripped=copy.deepcopy(actual);stripped[str(ADD_CID)]['nm_settings']=[n for n in stripped[str(ADD_CID)]['nm_settings']if n['nm_id']not in missing]
   assert same(stripped,cs),'Unrelated state changed during add';cs=actual;done(k,j,cs[str(ADD_CID)])
   try:
    mins=quote(ADD_CID,missing,'search');assert all(0<v<=28 for v in mins.values()),'Exact member minimum above target; no higher bid authorized'
   except Exception:
    expected=copy.deepcopy(cs);expected[str(ADD_CID)]['nm_settings']=[n for n in expected[str(ADD_CID)]['nm_settings']if n['nm_id']not in missing]
    rk,rj=txn('add_rollback','/adv/v0/auction/nms',{'nms':[{'advert_id':ADD_CID,'nms':{'add':[],'delete':missing}}]});cs=verify(expected);done(rk,rj,cs[str(ADD_CID)]);raise
   wrong=[nm for nm in missing if member(cs[str(ADD_CID)],nm)['bids_kopecks']['search']!=28]
   if wrong:
    expected=copy.deepcopy(cs)
    for nm in wrong:member(expected[str(ADD_CID)],nm)['bids_kopecks']['search']=28
    k,j=txn('add_bids','/api/advert/v1/bids',{'bids':[{'advert_id':ADD_CID,'nm_bids':[{'nm_id':nm,'bid_kopecks':28,'placement':'search'}for nm in wrong]}]});cs=verify(expected);done(k,j,cs[str(ADD_CID)])
  e['items'] +=[dict(kind='add',cid=ADD_CID,nm=nm,target=28,status='verified'if nm in missing else'already_done')for nm in ADDS]
  final=states(ids);assert same(final,cs)and prices()==pr,'Final protected state/price mismatch'
  assert len(e['items'])==23 and all(x['status']in('verified','already_done')for x in e['items'])
  registry=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in sorted(set(EXCLUDES)|{r[0]for r in BIDS}|{ADD_CID}):
   key=ROOT+':campaign:'+str(cid);receipt=dict(status='verified',kind='campaign_change',cabinet='token_3',before=before[str(cid)],after=final[str(cid)],parent=ROOT+':execution',verified_at=stamp())
   assert c.create(key,receipt);registry[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',registry)
  e.update(status='verified',after=final,prices_unchanged=True,other_campaigns_unchanged=True,completed_at=stamp());save()
 except Exception as ex:
  e.update(status='partial_or_uncertain'if e['steps']else'blocked',reason=str(ex)[:220]if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__,completed_at=stamp());save()
 finally:
  if leased:c.release(ROOT)
 print(json.dumps({k:e.get(k)for k in('status','wb_writes','reason')}))

if __name__=='__main__':main()

