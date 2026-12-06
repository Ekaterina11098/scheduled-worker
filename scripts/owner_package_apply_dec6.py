"""Exact owner-authorized 6Dec package; no prices, stock, starts or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_package_apply:2026-12-06:v1'
FUNDS={40933588:1200,41298169:900,40945478:100,41967612:300,42088552:100,42497529:550}
REF={40933588:1392,41298169:172,40945478:113,41967612:194,42088552:22,42497529:31}
CUTS=[(40945478,1535337769,'recommendations',14,11),(41325622,1535337770,'search',20,11),(41325622,1535337773,'search',12,11)]
DELETE=[1473246050,1473246054,1473246055]
ADD=1473243822
KEEP={2361542982,2361543285}
def member(cp,nm):return next((n for n in cp['nm_settings']if n['nm_id']==nm),None)
def same(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized']is True and a['telegram_forbidden']is True
  assert a['funds']=={str(k):v for k,v in FUNDS.items()}and a['keep366367']is True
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
 def budgets(ids):
  rows=ad('/api/advert/v2/budget','POST',{'advertIds':ids})['adverts'];assert {r['advertId']for r in rows}==set(ids)and all(r['currency']=='CNY'for r in rows)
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
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|set(FUNDS)|{41325622,41270309,41155909,42539415})
  cs=states(ids);before=copy.deepcopy(cs);pr=prices();bal=budgets(list(FUNDS));cfg=ad('/api/advert/v1/config')
  assert cfg['currency']=='CNY'and all(v*100>=cfg['minTopUp']for v in FUNDS.values())
  for cid in set(FUNDS)|{41325622,41270309}:
   cp=cs[str(cid)];assert cp['status']in(9,11)and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'
  for nm in KEEP:assert member(cs['42497529'],nm)['bids_kopecks']['search']==28
  keep_before={str(n):copy.deepcopy(member(cs['42497529'],n))for n in KEEP}
  pending=[]
  for cid,nm,zone,old,target in CUTS:
   n=member(cs[str(cid)],nm);assert n and n['bids_kopecks'][zone]in(old,target),'Unexpected current bid'
   if n['bids_kopecks'][zone]==target:e['items'].append(dict(kind='bid',cid=cid,nm=nm,status='already_done'))
   else:
    minimum=quote(cid,[nm],zone);assert 0<minimum.get(nm,999999)<=target
    pending.append((cid,nm,zone,target))
  assert pr[str(ADD)]['vendorCode']=='671-NoelBag-tiffany'
  source=c.get('china_agent:advertising_source:2026-12-06:v2');assert source
  model=source['full_growth_inputs']['economics']['rows'][str(ADD)]
  assert model['buyout']>0 and model['sample_size']>0
  fresh_msk=read_stock([pr[str(ADD)]['vendorCode']],'msk');assert fresh_msk['coverage_complete']and fresh_msk['cost_currency']=='CNY'
  sr=fresh_msk['rows'][0];price=pr[str(ADD)]['sizes'][0]['discountedPrice'];cost=sr['price']/100
  margin=model['buyout']*(price*.72-cost)-model['logistics_cny']-.05*price
  assert sr['stock']-sr['reserve']>0 and margin>0,'Addition economics failed'
  gua_nms={n['nm_id']for n in cs['42088552']['nm_settings']}|KEEP
  gua_arts=sorted({pr[str(n)]['vendorCode']for n in gua_nms})
  gua=read_stock(gua_arts,'guangzhou');assert gua['coverage_complete']and gua['cost_currency']=='CNY'
  cards=c.get('china_agent:owner_paused3_review:2026-12-05:v1:cards')['rows'];cm={x['nmID']:x for x in cards};gm={x['article']:x for x in gua['rows']}
  gm_out={}
  for nm in gua_nms:
   p=pr[str(nm)]['sizes'][0]['discountedPrice'];art=pr[str(nm)]['vendorCode'];st=gm[art];d=cm[nm]['dimensions']
   import math
   first=math.ceil((d['weightBrutto']-1e-8)*10)/10*43+8
   repeat=math.ceil(8+2*(max(d['width']*d['height']*d['length']/1000,1)-1))
   profit=.4*(p*.72-st['price']/100)-(.4*first+.6*repeat)-.05*p
   gm_out[str(nm)]=dict(article=art,price=p,cogs=st['price']/100,profit_at_40pct_buyout_and_5pct_drr=profit,stock_free=st['stock']-st['reserve'])
   assert st['price']>0 and st['stock']-st['reserve']>0 and profit>0,'GUA scenario or native stock failed'
  wanted={n['nm_id']for cp in cs.values()for n in cp['nm_settings']}|{ADD}
  chars=sorted({s['sizeID']for nm in wanted if str(nm)in pr for s in pr[str(nm)]['sizes']})
  published={}
  for wh in(2126188,2373413):
   rr=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
   published[str(wh)]={str(x['chrtId']):x['amount']for x in rr['stocks']}
  def stock(nm):return sum(published[str(w)].get(str(s['sizeID']),0)for w in(2126188,2373413)for s in pr[str(nm)]['sizes'])
  assert stock(ADD)>0 and all(stock(nm)>0 for nm in gua_nms),'Published stock missing: no guessed zero'
  # Refresh completed-day and current-day attribution; no automatic new actions.
  statistics=ad('/adv/v3/fullstats',params={'ids':','.join(map(str,FUNDS)),'beginDate':'2026-12-03','endDate':'2026-12-06'})
  e.update(before=before,prices_before=pr,budgets_before=bal,config=cfg,stock_msk_671=fresh_msk,stock_gua=gua,gua_models=gm_out,published_stock=published,statistics=statistics,addition_profit_at5=margin,keep366367_before=keep_before,preflight_completed_at=stamp())
  # Check recent private funding records and balance growth before any deposit.
  recent=c.req('GET',{'or':'(cache_key.like.china_agent:*:step:fund:*,cache_key.like.china_agent:*:step:deposit:*)','updated_at':'gte.2026-12-06T06:07:37Z','select':'cache_key,payload','order':'updated_at.desc','limit':100})
  suspected=[]
  for r in recent:
   key=r['cache_key'];p=r['payload']
   if key.startswith(ROOT):continue
   if any(s in key for s in(':step:fund:',':step:deposit:'))and p.get('status')in('submitting','accepted','uncertain','verified'):
    suspected.append(key)
  e['concurrent_funding_records']=suspected;save()
  assert not suspected,'New funding records need reconciliation; no replay'
  assert same(states(ids),cs)and prices()==pr,'Concurrent state or price change'
  for cid in FUNDS:assert bal[str(cid)]<=REF[cid]+2,'Newer deposit suspected'
  # Three reductions only.
  if pending:
   expected=copy.deepcopy(cs)
   for cid,nm,zone,target in pending:member(expected[str(cid)],nm)['bids_kopecks'][zone]=target
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':target,'placement':zone}for c2,nm,zone,target in pending if c2==cid]}for cid in sorted({x[0]for x in pending})]}
   k,j=txn('cuts','/api/advert/v1/bids','PATCH',body);cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in {x[0]for x in pending}})
   e['items'] +=[dict(kind='bid',cid=cid,nm=nm,target=target,status='verified')for cid,nm,zone,target in pending];save()
  remove=[nm for nm in DELETE if member(cs['41270309'],nm)]
  e['items'] +=[dict(kind='exclude',cid=41270309,nm=nm,status='already_done')for nm in DELETE if nm not in remove]
  if remove:
   expected=copy.deepcopy(cs);expected['41270309']['nm_settings']=[n for n in expected['41270309']['nm_settings']if n['nm_id']not in remove]
   k,j=txn('exclude','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':41270309,'nms':{'add':[],'delete':remove}}]});cs=verify(expected);done(k,j,cs['41270309'])
   e['items'] +=[dict(kind='exclude',cid=41270309,nm=nm,status='verified')for nm in remove];save()
  n=member(cs['40933588'],ADD)
  if not n:
   peer=next(n for n in cs['40933588']['nm_settings']if n['bids_kopecks']['recommendations']==28)['nm_id']
   assert 0<quote(40933588,[peer],'recommendations').get(peer,999999)<=28
   k,j=txn('add671','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':40933588,'nms':{'add':[ADD],'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if member(actual['40933588'],ADD):break
   assert member(actual['40933588'],ADD)
   check=copy.deepcopy(actual);check['40933588']['nm_settings']=[x for x in check['40933588']['nm_settings']if x['nm_id']!=ADD]
   assert same(check,cs);cs=actual;done(k,j,cs['40933588']);n=member(cs['40933588'],ADD)
  minimum=quote(40933588,[ADD],'recommendations').get(ADD,999999)
  if not 0<minimum<=28:
   if not member(before['40933588'],ADD):
    expected=copy.deepcopy(cs);expected['40933588']['nm_settings']=[x for x in expected['40933588']['nm_settings']if x['nm_id']!=ADD]
    k,j=txn('rollback671','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':40933588,'nms':{'add':[],'delete':[ADD]}}]});cs=verify(expected);done(k,j,cs['40933588'])
   e['items'].append(dict(kind='add',cid=40933588,nm=ADD,status='blocked',reason='Exact minimum exceeds28orunknown'))
  else:
   if n['bids_kopecks']['recommendations']!=28:
    assert not member(before['40933588'],ADD),'Existing other bid: do not overwrite'
    expected=copy.deepcopy(cs);member(expected['40933588'],ADD)['bids_kopecks']['recommendations']=28
    k,j=txn('bid671','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':40933588,'nm_bids':[{'nm_id':ADD,'bid_kopecks':28,'placement':'recommendations'}]}]});cs=verify(expected);done(k,j,cs['40933588'])
   e['items'].append(dict(kind='add',cid=40933588,nm=ADD,status='verified'if not member(before['40933588'],ADD)else'already_done'))
  save()
  for cid,amount in FUNDS.items():
   authority();assert same(states(ids),cs)and prices()==pr
   cb=budgets([cid])[str(cid)];assert cb<=bal[str(cid)]+2,'Concurrent deposit: do not repeat'
   acct=ad('/adv/v1/balance');assert acct['currency']=='CNY'
   typ=0 if acct.get('balance',0)>=amount else 1 if acct.get('net',0)>=amount else None
   assert typ is not None,'Insufficient advertising account funds'
   k,j=txn('fund:'+str(cid),'/adv/v1/budget/deposit','POST',{'sum':amount,'type':typ},{'id':cid})
   for delay in(0,2,4,8,12):
    if delay:time.sleep(delay)
    ab=budgets([cid])[str(cid)]
    if ab>=cb+amount-2:break
   assert ab>=cb+amount-2,'Deposit readback mismatch: never repeat'
   done(k,j,dict(cid=cid,before_budget=cb,after_budget=ab,amount_cny=amount))
   e['items'].append(dict(kind='fund',cid=cid,amount_cny=amount,before_budget=cb,after_budget=ab,status='verified'));save()
  final=states(ids);pa=prices();assert same(final,cs)and pa==pr
  assert all(member(final['42497529'],int(nm))==n for nm,n in keep_before.items())
  changed={40933588,40945478,41325622,41270309}
  assert all(projection(before[cid])==projection(final[cid])for cid in before if int(cid)not in changed)
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in set(FUNDS)|changed:
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified'if all(i['status']in('verified','already_done')for i in e['items'])else'partial',after=final,prices_after=pa,prices_unchanged=True,other_campaigns_unchanged=True,keep366367_unchanged=True,budgets_after=budgets(list(FUNDS)),total_funded_cny=sum(i.get('amount_cny',0)for i in e['items']if i['kind']=='fund'and i['status']=='verified'),verified_at=stamp());save()
  print(json.dumps({k:e[k]for k in('status','total_funded_cny','wb_writes','telegram_calls','prices_unchanged','other_campaigns_unchanged','keep366367_unchanged')}))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:280],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
