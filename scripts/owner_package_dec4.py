"""Exact Dec4 owner package. No retries of writes, no Telegram, no daily limits."""
import copy,json,os,time,math
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_package:2026-12-04:v1'
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and c.get(ROOT+':approval')==a and a['execution_authorized'] and a['owner_id']==5122667182
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; inspect, never replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},items=[],funding=[],wb_writes=0,telegram_calls=0,price_writes=0,stock_writes=0,moysklad_writes=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',copy.deepcopy(e))
 original=requests.sessions.Session.request;permit=None;lastquote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();path=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or path.endswith('/telegram_api_cache')and m=='POST')
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v1/balance','/adv/v3/fullstats')or m=='POST'and path in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and path=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and path=='/api/v3/warehouses'or m=='POST'and path.startswith('/api/v3/stocks/'))
  write=u.hostname=='advert-api.wildberries.ru'and permit==(m,path,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside exact approved scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal lastquote
  delay=max(0,13-(time.monotonic()-lastquote))if path=='/api/advert/v1/bids/min'else .8
  if delay:time.sleep(delay)
  if path=='/api/advert/v1/bids/min':lastquote=time.monotonic()
  r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
  assert r.ok,path+' HTTP '+str(r.status_code)
  return r.json()if r.content else None
 def transact(label,path,method='POST',body=None,params=None):
  nonlocal permit
  authority();key=ROOT+':step:'+label
  step=dict(status='submitting',path=path,method=method,body=body,params=params,submitted_at=stamp())
  assert c.create(key,step),'Never replay a submitted mutation';e['steps'][label]=key;save();permit=(method,path,body,params)
  try:
   e['wb_writes']+=1;save();response=api(path,method,body,params);step.update(status='accepted',response=response);c.put(key,step)
  except Exception as ex:step.update(status='uncertain',reason=str(ex)[:200]);c.put(key,step);raise
  finally:permit=None
  return key,step,response
 def done(key,step,after):step.update(status='verified',after=after,verified_at=stamp());c.put(key,step)
 def states(ids):
  out={}
  for start in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def cash(ids):
  rows=api('/api/advert/v2/budget','POST',{'advertIds':ids})['adverts'];assert len(rows)==len(ids)
  assert all(r.get('currency')=='CNY'or r['total']==0 and r.get('currency')in('',None)for r in rows)
  return {str(r['advertId']):r['total']for r in rows}
 def same(left,right):return {k:projection(v)for k,v in left.items()}=={k:projection(v)for k,v in right.items()}
 def member(cp,nm):return next((r for r in cp['nm_settings']if r['nm_id']==nm),None)
 def wait(fn):
  for i in range(8):
   try:return fn()
   except (AssertionError,ValueError):
    if i==7:raise
    time.sleep(4)
 def verify(expected):
  def check():
   got=states(list(map(int,expected)));assert same(got,expected),'Readback mismatch';return got
  return wait(check)
 def prices(wanted):
  out={}
  for off in range(0,10000,1000):
   rows=api('/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods']
   out.update({str(r['nmID']):r for r in rows if r['nmID']in wanted})
   if len(rows)<1000:break
  assert set(out)==set(map(str,wanted));return out
 def price(g):
  assert g['currencyIsoCode4217']=='CNY';values={s['discountedPrice']for s in g['sizes']};assert len(values)==1
  value=next(iter(values));assert value>0;return value
 def pub(whs,pr):
  chars=sorted({s['sizeID']for g in pr.values()for s in g['sizes']});return {str(w['id']):api('/api/v3/stocks/'+str(w['id']),'POST',{'chrtIds':chars},host='marketplace-api.wildberries.ru')['stocks']for w in whs}
 def amount(g,stocks,warehouse=None):
  chars={s['sizeID']for s in g['sizes']};rows=stocks[str(warehouse)]if warehouse else [r for rr in stocks.values()for r in rr]
  return sum(r['amount']for r in rows if r['chrtId']in chars)
 def quote(cid,nms,zone):
  kind='recommendation'if zone=='recommendations'else'search';raw=api('/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=nms,payment_type='cpc',placement_types=[kind]))
  out={r['nm_id']:next(b['value']for b in r['bids']if b['type']==kind and b['currency']=='CNY')for r in raw['bids']};assert set(out)==set(nms);return out
 def deposit(cid,amount_cny,label):
  before=cash([cid])[str(cid)];wallet=api('/adv/v1/balance');assert wallet['currency']=='CNY'
  source=0 if wallet.get('balance',0)>=amount_cny else 1 if wallet.get('net',0)>=amount_cny else None;assert source is not None,'Insufficient advertising wallet'
  key,step,_=transact(label,'/adv/v1/budget/deposit',body={'sum':amount_cny,'type':source},params={'id':cid})
  def check():
   after=cash([cid])[str(cid)];assert before+amount_cny-5<=after<=before+amount_cny;return after
  after=wait(check);step.update(amount_cny=amount_cny,before_budget=before,after_budget=after);done(key,step,states([cid])[str(cid)])
  record=dict(campaign_id=cid,amount_cny=amount_cny,before=before,after=after,status='verified',receipt_key=key);e['funding'].append(record);save()
 try:
  validate_identity(c,WB());cfg=api('/api/advert/v1/config');assert cfg['currency']=='CNY'
  listing=api('/adv/v1/promotion/count');ids=sorted({r['advertId']for g in listing['adverts']if g['status']in(9,11)for r in g['advert_list']}|set(a['campaign_ids']))
  cs=states(ids);before=copy.deepcopy(cs);wanted=set(a['nm_ids'])|set(a['new_test']['bids'])
  wanted=set(map(int,wanted));pr=prices(wanted);whs=api('/api/v3/warehouses',host='marketplace-api.wildberries.ru');stocks=pub(whs,pr)
  e.update(before=before,prices_before=pr,published_before=stocks,warehouses=whs,budgets_before=cash(a['campaign_ids']));save()
  for spec in a['items']:
   i=dict(spec,status='ready');e['items'].append(i);cp=cs[str(i['campaign_id'])];g=pr[str(i['nm_id'])];n=member(cp,i['nm_id'])
   try:
    assert cp['currency']=='CNY'and cp['status']in(9,11)and cp['settings']['payment_type']=='cpc'and cp['bid_type']=='manual'
    assert g['vendorCode']==i['article'];price(g)
    if i.get('zero_stock_only'):
     chars={s['sizeID']for s in g['sizes']}
     complete=all(chars<={r['chrtId']for r in rows}for rows in stocks.values())
     if not complete or amount(g,stocks)>0:i.update(status='held',reason='Keep38: stock positive or full zero not confirmed');continue
    if i['kind']=='exclude':
     if not n:i['status']='already_done';continue
     assert cp['restrictions']['can_change_nms']
    else:
     assert n and cp['settings']['placements'][i['placement']]
     current=n['bids_kopecks'][i['placement']]
     if current==i['target_minor']:i['status']='already_done';continue
     assert current==i['old_minor'],'Current bid differs from approved baseline'
     assert i['target_minor']%cfg['cpcStep']==0
   except (AssertionError,KeyError,ValueError)as ex:i.update(status='blocked',reason=str(ex)or type(ex).__name__)
  for cid in sorted({i['campaign_id']for i in e['items']if i['kind']=='bid'and i['status']=='ready'}):
   selected=[i for i in e['items']if i['campaign_id']==cid and i['kind']=='bid'and i['status']=='ready'];q=quote(cid,[i['nm_id']for i in selected],selected[0]['placement'])
   for i in selected:
    i['minimum_minor']=q[i['nm_id']]
    if q[i['nm_id']]>i['target_minor']:i.update(status='blocked',reason='Current minimum exceeds approved target')
  save();assert same(states(ids),cs),'Concurrent campaign change'
  for kind in ('exclude','bid'):
   selected=[i for i in e['items']if i['kind']==kind and i['status']=='ready']
   if not selected:continue
   expected=copy.deepcopy(cs)
   for i in selected:
    if kind=='exclude':expected[str(i['campaign_id'])]['nm_settings']=[n for n in expected[str(i['campaign_id'])]['nm_settings']if n['nm_id']!=i['nm_id']]
    else:member(expected[str(i['campaign_id'])],i['nm_id'])['bids_kopecks'][i['placement']]=i['target_minor']
   if kind=='exclude':body={'nms':[{'advert_id':cid,'nms':{'add':[],'delete':[i['nm_id']for i in selected if i['campaign_id']==cid]}}for cid in sorted({i['campaign_id']for i in selected})]};path='/adv/v0/auction/nms'
   else:body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':i['nm_id'],'bid_kopecks':i['target_minor'],'placement':i['placement']}for i in selected if i['campaign_id']==cid]}for cid in sorted({i['campaign_id']for i in selected})]};path='/api/advert/v1/bids'
   assert same(states(ids),cs);key,step,_=transact(kind,path,'PATCH',body);cs=verify(expected);done(key,step,cs)
   for i in selected:i.update(status='verified',verified_at=stamp())
   save()
  for f in a['funding']:
   cid=f['campaign_id'];assert same(states(ids),cs)
   b=cash([cid])[str(cid)]
   if b>=f['reserve_cny']:e['funding'].append(dict(campaign_id=cid,status='not_needed',balance=b));save();continue
   assert b<=f['balance_before']+2,'Possible intervening funding; no duplicate'
   assert cs[str(cid)]['status']==9
   deposit(cid,f['max_cny'],'deposit:'+str(cid))
  # Register verified existing-campaign state before a separately blocked new launch.
  final=states(ids);assert same(final,cs);registry=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in sorted({i['campaign_id']for i in e['items']if i['status']=='verified'}):
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'));registry[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',registry);e['existing_package_verified_at']=stamp();save()
  new=a['new_test'];nids=sorted(map(int,new['bids']));ns=set(nids)
  try:
   assert not any(cp['settings']['name']==new['name']for cp in cs.values()),'Matching test campaign already exists'
   draft_ids=sorted({r['advertId']for g in listing['adverts']if g['status']not in(7,9,11)for r in g['advert_list']})
   if draft_ids:assert not any(cp['settings']['name']==new['name']for cp in states(draft_ids).values()),'Matching draft exists; reconcile instead of create'
   old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');assert old['status']=='complete'
   assert (datetime.now(timezone.utc)-datetime.fromisoformat(old['own']['observed_at'])).total_seconds()<86400
   prs=dict(rows=[dict(nm_id=n,article=pr[str(n)]['vendorCode'],seller_price=price(pr[str(n)]),size_ids=[s['sizeID']for s in pr[str(n)]['sizes']])for n in nids],observed_at=stamp())
   st=read_stock([p['article']for p in prs['rows']],'msk');assert st['coverage_complete']and st['cost_currency']=='CNY'
   models=model_rows(dict(products=old['own'],prices=prs,stock=st,fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
   assert not models['missing'];assert set(models['rows'])==set(map(str,nids))
   for n in nids:
    m=models['rows'][str(n)];assert m['expected_margin_before_ads_cny']>price(pr[str(n)])*.05 and m['stock_free']>0 and amount(pr[str(n)],stocks,2126188)>0,'New test availability/economics not verified: '+str(n)
   e['new_preflight']=dict(prices=prs,stock=st,economics=models,published=stocks);save()
   reference=next(n['nm_id']for n in cs['41298169']['nm_settings']if n['subject']['id']==50)
   assert quote(41298169,[reference],'search')[reference]<=min(new['bids'].values())
   assert prices(ns)=={str(n):pr[str(n)]for n in nids},'Concurrent price change'
   key,step,response=transact('new:create','/adv/v2/seacat/save-ad',body=dict(name=new['name'],nms=nids,bid_type='manual',payment_type='cpc',placement_types=['search']))
   cid=response if type(response)is int else response.get('advertId');assert type(cid)is int and cid>0;e['new_campaign_id']=cid;save()
   def newcheck(status,bids=False):
    cp=states([cid])[str(cid)];assert cp['status']==status and cp['currency']=='CNY'and cp['settings']['name']==new['name']and cp['settings']['payment_type']=='cpc'and cp['bid_type']=='manual'
    assert cp['settings']['placements']==dict(search=True,recommendations=False)and {n['nm_id']for n in cp['nm_settings']}==ns
    assert all(n['subject']['id']==50 for n in cp['nm_settings'])
    if bids:assert all(n['bids_kopecks']['search']==new['bids'][str(n['nm_id'])]and n['bids_kopecks'].get('recommendations',0)==0 for n in cp['nm_settings'])
    return cp
   draft=wait(lambda:newcheck(4));done(key,step,draft)
   q=quote(cid,nids,'search');assert all(q[n]<=new['bids'][str(n)]for n in nids),'New minimum above approved bids'
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':n,'bid_kopecks':new['bids'][str(n)],'placement':'search'}for n in nids]}]}
   key,step,_=transact('new:bids','/api/advert/v1/bids','PATCH',body);done(key,step,wait(lambda:newcheck(4,True)))
   assert cash([cid])[str(cid)]==0;deposit(cid,new['funding_cny'],'new:deposit')
   key,step,_=transact('new:start','/adv/v0/start','GET',params={'id':cid});after=wait(lambda:newcheck(9,True));done(key,step,after)
   receipt=ROOT+':campaign:'+str(cid);c.put(receipt,dict(status='verified',before=draft,after=after,verified_at=stamp(),execution_key=ROOT+':execution'))
   registry=c.get('china_agent:verified_campaign_state:v1')or{};registry[str(cid)]=receipt;c.put('china_agent:verified_campaign_state:v1',registry)
   tracking=c.get('china_agent:new_ad_tests:tracking:v1')or{'plans':{}}
   tracking.setdefault('plans',{})['owner-test8-20261204']=dict(status='active',campaign_ids=[cid],started_at=stamp(),execution_key=receipt,budget_cny=300,auto_topup=False,existing_reports=True,items=[dict(name=new['name'],payment_type='cpc',bid_type='manual',placements=['search'],budget_cny=300,auto_topup=False,skus=[dict(nm_id=n,bid_minor=new['bids'][str(n)])for n in nids])],evaluation=dict(excluded_change_day='2026-12-04',first_full_day='2026-12-05',earliest_review='2026-12-06'),economics=models['rows'])
   c.put('china_agent:new_ad_tests:tracking:v1',tracking);e['new_test_status']='verified';save()
  except Exception as ex:e.update(new_test_status='blocked',new_test_reason=str(ex)[:250]or type(ex).__name__);save()
  e.update(after=states(ids),budgets_after=cash(a['campaign_ids']+([e['new_campaign_id']]if e.get('new_campaign_id')else[])),prices_after=prices(wanted),completed_at=stamp())
  e['prices_unchanged']=e['prices_after']==pr;e['status']='verified'if e.get('new_test_status')=='verified'and all(i['status']in('verified','already_done','held')for i in e['items'])else'partial'
  e['total_funded_cny']=sum(f.get('amount_cny',0)for f in e['funding']);save()
  print(json.dumps({k:e.get(k)for k in('status','wb_writes','new_campaign_id','new_test_status','new_test_reason','total_funded_cny','prices_unchanged')}))
 except Exception as ex:
  uncertain=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='uncertain'if uncertain else'partial'if e['wb_writes']else'blocked',reason=str(ex)[:250]or type(ex).__name__,completed_at=stamp());save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()