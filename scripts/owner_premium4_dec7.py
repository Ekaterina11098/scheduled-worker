"""One exact private owner package; no prices, stock, starts or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_premium4:2026-12-07:v1'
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
  scope={r['cid']for r in a['actions']}
  inv=ad('/adv/v1/promotion/count')
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|scope)
  before=states(ids);cs=copy.deepcopy(before);pr=prices();bal=budgets(list(scope))
  rows=[];identities={}
  for action in a['actions']:
   matches=[g for g in pr.values()if g['vendorCode']==action['article']]
   assert len(matches)==1,'Exact live vendor not unique: '+action['article']
   nm=matches[0]['nmID'];identities[str(nm)]=action['article']
   r=dict(action,nm=nm);cp=cs[str(r['cid'])]
   assert cp['currency']=='CNY'and cp['status']==9 and cp['settings']['payment_type']=='cpc'and cp['settings']['placements'][r['zone']],'Campaign state differs'
   current=member(cp,nm)
   if r['kind']=='bid':
    assert current and current['bids_kopecks'][r['zone']]in(r['old'],r['target']),'Unexpected existing bid'
    r['pending']=current['bids_kopecks'][r['zone']]!=r['target']
    assert 0<quote(r['cid'],[nm],r['zone']).get(nm,999999)<=r['target'],'Minimum above approved target'
   else:
    assert r['kind']=='add'
    r['pending']=current is None
    if current:assert current['bids_kopecks'][r['zone']]==r['target'],'Existing addition bid differs'
    else:
     assert len(cp['nm_settings'])<50,'Campaign full'
     peer=next(n['nm_id']for n in cp['nm_settings']if n['bids_kopecks'][r['zone']]==r['target'])
     assert 0<quote(r['cid'],[peer],r['zone']).get(peer,999999)<=r['target'],'Peer minimum above target'
   rows.append(r)
  ms=read_stock(list(identities.values()),'msk');assert ms['coverage_complete']and ms['cost_currency']=='CNY','Incomplete native stock'
  sm={r['article']:r for r in ms['rows']};source=c.get(a['source_key']);assert source['status']=='complete'
  models={}
  for n,art in identities.items():
   row=sm[art];g=pr[n];vs={z['discountedPrice']for z in g['sizes']};assert len(vs)==1
   price=next(iter(vs));assert price>0 and row['price']>0 and row['stock']-row['reserve']>0,'Missing price,cost or free stock: '+art
   base=source['full_growth_inputs']['economics']['rows'][n];assert base['period_to']>='2026-12-06'
   q=a['scenario_buyout'];cost=row['price']/100
   profit=q*(price*(1-(base['commission_pct']+base['tax_pct']+base['payment_reserve_pct'])/100)-cost)-base['logistics_cny']-.05*price
   assert profit>0,'Scenario at DRR5 not positive: '+art
   models[n]=dict(article=art,price=price,cogs=cost,scenario_buyout=q,profit_at_drr5=profit,scenario_not_actual=True,historical_logistics=True)
  chars=[v['sizeID']for n in identities for v in pr[n]['sizes']]
  posted={}
  for wh in(2126188,2373413):posted[str(wh)]=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
  for n in identities:
   ch={z['sizeID']for z in pr[n]['sizes']}
   assert sum(x['amount']for rr in posted.values()for x in rr['stocks']if x['chrtId']in ch)>0,'No published stock: '+identities[n]
  e.update(before=before,prices_before=pr,budget_before=bal,native_stock=ms,published_stock=posted,models=models,resolved_actions=rows,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state or price change'
  pending=[r for r in rows if r['kind']=='bid'and r['pending']]
  if pending:
   expected=copy.deepcopy(cs)
   for r in pending:member(expected[str(r['cid'])],r['nm'])['bids_kopecks'][r['zone']]=r['target']
   req={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':r['nm'],'bid_kopecks':r['target'],'placement':r['zone']}for r in pending if r['cid']==cid]}for cid in sorted({r['cid']for r in pending})]}
   k,j=txn('bids','/api/advert/v1/bids','PATCH',req);cs=verify(expected);done(k,j,{str(cid):cs[str(cid)]for cid in {r['cid']for r in pending}})
  e['items']=[dict(kind='bid',cid=r['cid'],nm=r['nm'],article=r['article'],target=r['target'],status='verified'if r['pending']else'already_done')for r in rows if r['kind']=='bid'];save()
  for r in [x for x in rows if x['kind']=='add']:
   cid,nm,zone,target=r['cid'],r['nm'],r['zone'],r['target']
   if not r['pending']:
    e['items'].append(dict(kind='add',cid=cid,nm=nm,article=r['article'],target=target,status='already_done'));save();continue
   assert same(states(ids),cs)and prices()==pr,'Concurrent state changed before addition'
   label='add:'+str(cid)+':'+str(nm)
   k,j=txn(label,'/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':cid,'nms':{'add':[nm],'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if member(actual[str(cid)],nm):break
   assert member(actual[str(cid)],nm),'Addition not readback'
   check=copy.deepcopy(actual);check[str(cid)]['nm_settings']=[n for n in check[str(cid)]['nm_settings']if n['nm_id']!=nm]
   assert same(check,cs),'Unrelated state changed during add'
   cs=actual;done(k,j,cs[str(cid)])
   exact=quote(cid,[nm],zone).get(nm,999999)
   if not 0<exact<=target:
    expected=copy.deepcopy(cs);expected[str(cid)]['nm_settings']=[n for n in expected[str(cid)]['nm_settings']if n['nm_id']!=nm]
    k,j=txn(label+':rollback','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':cid,'nms':{'add':[],'delete':[nm]}}]});cs=verify(expected);done(k,j,cs[str(cid)])
    e['items'].append(dict(kind='add',cid=cid,nm=nm,article=r['article'],status='blocked',reason='Exact minimum above approved target'));save();continue
   if member(cs[str(cid)],nm)['bids_kopecks'][zone]!=target:
    expected=copy.deepcopy(cs);member(expected[str(cid)],nm)['bids_kopecks'][zone]=target
    k,j=txn(label+':bid','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':target,'placement':zone}]}]});cs=verify(expected);done(k,j,cs[str(cid)])
   e['items'].append(dict(kind='add',cid=cid,nm=nm,article=r['article'],target=target,status='verified',exact_minimum=exact));save()
  final=verify(cs);assert prices()==pr,'Prices changed externally'
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in scope:
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified'if all(r['status']in('verified','already_done')for r in e['items'])else'partial',after=final,prices_unchanged=True,other_campaigns_unchanged=True,budget_after=budgets(list(scope)),verified_at=stamp());save()
  print('Private execution receipt saved')
 except Exception as ex:
  e.update(status='needs_readback'if e['wb_writes']else'blocked_before_write',reason=type(ex).__name__+': '+str(ex)[:220],stopped_at=stamp());save()
  raise RuntimeError('Stopped inspect private receipt never replay writes')from None
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
