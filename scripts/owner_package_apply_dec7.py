"""One exact private owner package; no prices, stock, starts or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_package_apply:2026-12-07:v1'
def member(cp,nm):return next((n for n in cp['nm_settings']if n['nm_id']==nm),None)
def same(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 assert a
 FUNDS={int(k):v for k,v in a['funds'].items()};REF={int(k):v for k,v in a['balance_refs'].items()}
 CUTS=[tuple(x)for x in a['bids']];EXCLUDES={int(k):v for k,v in a['exclude'].items()};ADD=a['add']['nm'];ADD_CID=a['add']['cid'];KEEP={a['keep366']}
 assertscope=set(FUNDS)|{x[0]for x in CUTS}|set(EXCLUDES)|{ADD_CID}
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
 def save():c.put(ROOT+':execution',e)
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
  inv=ad('/adv/v1/promotion/count')
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|assertscope)
  cs=states(ids);before=copy.deepcopy(cs);pr=prices();bal=budgets(list(FUNDS));cfg=ad('/api/advert/v1/config')
  assert cfg['currency']=='CNY'and all(v*100>=cfg['minTopUp']for v in FUNDS.values())
  source=c.get(a['source_key']);assert source and source['status']=='complete'
  assert all(cs[str(cid)]['currency']=='CNY'and cs[str(cid)]['settings']['payment_type']=='cpc'and cs[str(cid)]['status']in(9,11)for cid in assertscope)
  expected_identity={int(k):v for k,v in a['identities'].items()}
  for nm,art in expected_identity.items():assert pr[str(nm)]['vendorCode']==art,'Article identity differs'
  def pprice(nm):
   g=pr[str(nm)];vs={v['discountedPrice']for v in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(vs)==1
   p=next(iter(vs));assert p>0;return p
  pending=[]
  for cid,nm,zone,old,target in CUTS:
   cp=cs[str(cid)];n=member(cp,nm);assert n and cp['settings']['placements'][zone]
   assert n['bids_kopecks'][zone]in(old,target),'Unexpected current bid: '+str(nm)
   if n['bids_kopecks'][zone]==target:e['items'].append(dict(kind='bid',cid=cid,nm=nm,status='already_done'))
   else:pending.append((cid,nm,zone,target))
  for cid in sorted({r[0]for r in pending}):
   group=[r for r in pending if r[0]==cid];zone=group[0][2]
   assert all(r[2]==zone for r in group)
   minimum=quote(cid,[r[1]for r in group],zone)
   for _,nm,_,target in group:assert 0<minimum.get(nm,999999)<=target,'Minimum above owner target'
  # Exact new placement only. Quote a currently eligible peer before adding.
  existing_add=member(cs[str(ADD_CID)],ADD)
  if existing_add:assert existing_add['bids_kopecks']['recommendations']==a['add']['target']
  else:
   peer=next(n['nm_id']for n in cs[str(ADD_CID)]['nm_settings']if n['bids_kopecks']['recommendations']==a['add']['target'])
   assert 0<quote(ADD_CID,[peer],'recommendations').get(peer,999999)<=a['add']['target']
  growth_nms={nm for cid,nm,zone,old,target in CUTS if target>old}|{ADD}
  ms=read_stock([pr[str(n)]['vendorCode']for n in sorted(growth_nms)],'msk')
  assert ms['coverage_complete']and ms['cost_currency']=='CNY'
  sm={r['article']:r for r in ms['rows']};models={}
  for nm in growth_nms:
   art=pr[str(nm)]['vendorCode'];r=sm[art];base=source['full_growth_inputs']['economics']['rows'][str(nm)]
   assert r['price']>0 and r['stock']-r['reserve']>0 and base['buyout']>0
   p=pprice(nm);q=base['buyout'];cost=r['price']/100
   before_ads=q*(p*(1-(base['commission_pct']+base['tax_pct']+base['payment_reserve_pct'])/100)-cost)-base['logistics_cny']
   threshold=a['economic_test_drr'].get(str(nm),.05)
   profit=before_ads-p*threshold
   assert profit>0,'Current growth economics failed: '+str(nm)
   models[str(nm)]=dict(article=art,price=p,cogs=cost,model_buyout=q,profit_at_test_drr=profit,test_drr=threshold,preliminary=True)
  gua_nms={n['nm_id']for n in cs[str(a['gua_campaign'])]['nm_settings']}
  gua=read_stock([pr[str(n)]['vendorCode']for n in sorted(gua_nms)],'guangzhou')
  assert gua['coverage_complete']and gua['cost_currency']=='CNY'
  cards=c.get(a['gua_cards_key'])['rows'];cm={x['nmID']:x for x in cards};gm={r['article']:r for r in gua['rows']};gmout={}
  import math
  for nm in gua_nms:
   art=pr[str(nm)]['vendorCode'];r=gm[art];p=pprice(nm);d=cm[nm]['dimensions']
   first=math.ceil((d['weightBrutto']-1e-8)*10)/10*43+8
   repeat=math.ceil(8+2*(max(d['width']*d['height']*d['length']/1000,1)-1))
   profit=.4*(p*.72-r['price']/100)-(.4*first+.6*repeat)-.05*p
   assert r['price']>0 and r['stock']-r['reserve']>0 and profit>0,'China route scenario failed'
   gmout[str(nm)]=dict(article=art,price=p,cogs=r['price']/100,profit_at40pct_buyout_and5pct_drr=profit,stock_free=r['stock']-r['reserve'],scenario_not_actual_buyout=True)
  wanted=growth_nms|gua_nms|{a['clearance_nm']}
  chars=sorted({z['sizeID']for n in wanted for z in pr[str(n)]['sizes']})
  published={}
  for wh in(2126188,2373413):
   rr=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
   published[str(wh)]={str(x['chrtId']):x['amount']for x in rr['stocks']}
  def positive(nm):return any(published[str(w)].get(str(z['sizeID']),0)>0 for w in(2126188,2373413)for z in pr[str(nm)]['sizes'])
  assert all(positive(n)for n in growth_nms|gua_nms),'Growth or China published availability not confirmed'
  stats=ad('/adv/v3/fullstats',params={'ids':','.join(map(str,assertscope)),'beginDate':a['stats_from'],'endDate':a['stats_to']})
  assert isinstance(stats,list)
  # Clearance economics: attempt both real store valuations; never substitute zero COGS.
  clear=dict(status='unresolved',nm=a['clearance_nm'],price=pprice(a['clearance_nm']))
  clear_art=pr[str(a['clearance_nm'])]['vendorCode'];clear_reads={}
  for role in('msk','guangzhou'):
   try:
    rr=read_stock([clear_art],role);clear_reads[role]=rr
    if rr['coverage_complete']and rr['cost_currency']=='CNY':
     row=rr['rows'][0]
     if row.get('price',0)>0 and row.get('stock',0)-row.get('reserve',0)>0:clear.update(valuation_role=role,cogs=row['price']/100,stock_free=row['stock']-row['reserve'])
   except Exception as ex:clear_reads[role]=dict(error=type(ex).__name__+': '+str(ex)[:100])
  clear['reads']=clear_reads
  e.update(before=before,prices_before=pr,budgets_before=bal,config=cfg,stock_msk=ms,growth_models=models,stock_gua=gua,gua_models=gmout,published_stock=published,statistics=stats,clearance_check=clear,preflight_completed_at=stamp())
  # Disclosed remaining clearance uncertainty was explicitly accepted as a bounded fixed funding test.
  assert a['clearance_fixed_test_after_disclosed_gap']is True and FUNDS[a['clearance_cid']]==a['clearance_fixed_amount']
  clear['funding_basis']='Owner accepted exact fixed test after explicit economics gap; not proven small loss'
  # Store no business data in public workflow logs.
  e['funding_holds']=[]
  for cid in FUNDS:
   if bal[str(cid)]>REF[cid]+2:e['funding_holds'].append(dict(cid=cid,status='held',reason='Balance above reference: possible intervening deposit'))
  save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state or price change'
  # Apply only the three approved exclusions.
  removal={cid:[nm for nm in nms if member(cs[str(cid)],nm)]for cid,nms in EXCLUDES.items()}
  for cid,nms in EXCLUDES.items():
   for nm in nms:
    if nm not in removal[cid]:e['items'].append(dict(kind='exclude',cid=cid,nm=nm,status='already_done'))
  if any(removal.values()):
   expected=copy.deepcopy(cs)
   for cid,nms in removal.items():
    expected[str(cid)]['nm_settings']=[n for n in expected[str(cid)]['nm_settings']if n['nm_id']not in nms]
    assert expected[str(cid)]['nm_settings'],'Cannot empty campaign'
   body={'nms':[{'advert_id':cid,'nms':{'add':[],'delete':nms}}for cid,nms in removal.items()if nms]}
   k,j=txn('exclude','/adv/v0/auction/nms','PATCH',body);cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in EXCLUDES})
   e['items'] +=[dict(kind='exclude',cid=cid,nm=nm,status='verified')for cid,nms in removal.items()for nm in nms];save()
  if pending:
   expected=copy.deepcopy(cs)
   for cid,nm,zone,target in pending:member(expected[str(cid)],nm)['bids_kopecks'][zone]=target
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':target,'placement':zone}for c2,nm,zone,target in pending if c2==cid]}for cid in sorted({r[0]for r in pending})]}
   assert same(states(ids),cs)
   k,j=txn('bids','/api/advert/v1/bids','PATCH',body);cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in {r[0]for r in pending}})
   e['items'] +=[dict(kind='bid',cid=cid,nm=nm,target=target,status='verified')for cid,nm,zone,target in pending];save()
  if not existing_add:
   assert same(states(ids),cs)
   k,j=txn('addition','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':ADD_CID,'nms':{'add':[ADD],'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if member(actual[str(ADD_CID)],ADD):break
   assert member(actual[str(ADD_CID)],ADD)
   check=copy.deepcopy(actual);check[str(ADD_CID)]['nm_settings']=[n for n in check[str(ADD_CID)]['nm_settings']if n['nm_id']!=ADD]
   assert same(check,cs),'Unrelated state changed during add'
   cs=actual;done(k,j,cs[str(ADD_CID)])
  n=member(cs[str(ADD_CID)],ADD);minimum=quote(ADD_CID,[ADD],'recommendations').get(ADD,999999)
  if not 0<minimum<=a['add']['target']:
   if not existing_add:
    expected=copy.deepcopy(cs);expected[str(ADD_CID)]['nm_settings']=[r for r in expected[str(ADD_CID)]['nm_settings']if r['nm_id']!=ADD]
    k,j=txn('addition_rollback','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':ADD_CID,'nms':{'add':[],'delete':[ADD]}}]});cs=verify(expected);done(k,j,cs[str(ADD_CID)])
   e['items'].append(dict(kind='add',cid=ADD_CID,nm=ADD,status='blocked',reason='Exact minimum exceeds approved rate'))
  else:
   if n['bids_kopecks']['recommendations']!=a['add']['target']:
    assert not existing_add
    expected=copy.deepcopy(cs);member(expected[str(ADD_CID)],ADD)['bids_kopecks']['recommendations']=a['add']['target']
    k,j=txn('addition_bid','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':ADD_CID,'nm_bids':[{'nm_id':ADD,'bid_kopecks':a['add']['target'],'placement':'recommendations'}]}]});cs=verify(expected);done(k,j,cs[str(ADD_CID)])
   e['items'].append(dict(kind='add',cid=ADD_CID,nm=ADD,status='already_done'if existing_add else'verified'))
  save()
  # Each fixed amount has an immutable single-submit journal. Do not retry deposits.
  for cid,amount in FUNDS.items():
   if any(x['cid']==cid for x in e['funding_holds']):continue
   authority();assert same(states(ids),cs)and prices()==pr
   cb=budgets([cid])[str(cid)]
   if cb>bal[str(cid)]+2:
    e['funding_holds'].append(dict(cid=cid,status='held',reason='Intervening budget growth'));save();continue
   if cb>=a['reserves'][str(cid)]:
    e['items'].append(dict(kind='fund',cid=cid,status='not_needed',balance=cb));save();continue
   acct=ad('/adv/v1/balance');assert acct['currency']=='CNY'
   typ=0 if acct.get('balance',0)>=amount else 1 if acct.get('net',0)>=amount else None
   if typ is None:
    e['funding_holds'].append(dict(cid=cid,status='held',reason='Insufficient advertising account funds'));save();continue
   k,j=txn('fund:'+str(cid),'/adv/v1/budget/deposit','POST',{'sum':amount,'type':typ,'return':True},{'id':cid})
   for delay in(0,2,4,8,12):
    if delay:time.sleep(delay)
    ab=budgets([cid])[str(cid)]
    if cb+amount-5<=ab<=cb+amount+1:break
   assert cb+amount-5<=ab<=cb+amount+1,'Deposit readback mismatch: never repeat'
   done(k,j,dict(cid=cid,before_budget=cb,after_budget=ab,amount_cny=amount))
   e['items'].append(dict(kind='fund',cid=cid,amount_cny=amount,before_budget=cb,after_budget=ab,status='verified'));save()
  final=states(ids);pa=prices();assert same(final,cs)and pa==pr
  # The expected state was derived only from approved mutations; verifies every protected member, bid and status.
  for nm in KEEP:assert member(final[str(a['keep366_cid'])],nm)==member(before[str(a['keep366_cid'])],nm)
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  changed={r[0]for r in pending}|set(EXCLUDES)|{ADD_CID}|set(FUNDS)
  for cid in changed:
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified'if not e['funding_holds']and all(i['status']in('verified','already_done','not_needed')for i in e['items'])else'partial',after=final,prices_after=pa,prices_unchanged=True,other_campaigns_unchanged=True,keep366_unchanged=True,budgets_after=budgets(list(FUNDS)),total_funded_cny=sum(i.get('amount_cny',0)for i in e['items']if i['kind']=='fund'and i['status']=='verified'),verified_at=stamp());save()
  print('Completed; inspect the verified private execution receipt')
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:280],completed_at=stamp());save()
  raise RuntimeError('Stopped; inspect private execution journal, never replay business writes')from None
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
