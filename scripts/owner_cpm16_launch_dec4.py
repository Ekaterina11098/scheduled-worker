"""One exact owner-approved unified CPM test. No repeated writes, no Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp,WB,validate_identity,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_cpm16_launch:2026-12-04:v2'
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and c.get(ROOT+':approval')==a and a['execution_authorized']and a['owner_id']==5122667182
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; reconcile receipts, never replay');return
 e=dict(status='preflight',created_at=stamp(),approval_key=ROOT+':approval',steps={},wb_writes=0,telegram_calls=0,price_writes=0,stock_writes=0,moysklad_writes=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 original=requests.sessions.Session.request;permit=None;lastquote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and p.endswith('/telegram_api_cache'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/api/advert/v1/config','/adv/v1/balance','/api/advert/v4/fullstats')or m=='POST'and p in('/api/advert/v1/bids/min','/api/advert/v2/budget'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2126188'
  write=u.hostname=='advert-api.wildberries.ru'and permit==(m,p,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside exact approved test'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal lastquote
  delay=max(0,13-(time.monotonic()-lastquote))if path=='/api/advert/v1/bids/min'else .8
  if delay:time.sleep(delay)
  if path=='/api/advert/v1/bids/min':lastquote=time.monotonic()
  r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code)
  return r.json()if r.content else None
 def write(label,path,method='POST',body=None,params=None):
  nonlocal permit
  authority();key=ROOT+':step:'+label;step=dict(status='submitting',path=path,method=method,body=body,params=params,submitted_at=stamp())
  assert c.create(key,step),'Never repeat submitted write';e['steps'][label]=key;save();permit=(method,path,body,params)
  try:
   e['wb_writes']+=1;save();result=api(path,method,body,params);step.update(status='accepted',response=result);c.put(key,step)
  except Exception as ex:step.update(status='uncertain',reason=str(ex)[:200]);c.put(key,step);raise
  finally:permit=None
  return key,step,result
 def verified(key,step,after):step.update(status='verified',after=after,verified_at=stamp());c.put(key,step)
 def states(ids):
  out={}
  for start in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def budget(cid):
  rr=api('/api/advert/v2/budget','POST',{'advertIds':[cid]})['adverts'];assert len(rr)==1 and rr[0]['advertId']==cid and (rr[0]['currency']=='CNY'or rr[0]['total']==0 and rr[0]['currency']in('',None));return rr[0]['total']
 def wait(fn):
  for attempt in range(12):
   try:return fn()
   except (AssertionError,ValueError):
    if attempt==11:raise
    time.sleep(4)
 def prices():
  found={}
  for off in range(0,10000,1000):
   rr=api('/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];found.update({str(g['nmID']):g for g in rr if str(g['nmID'])in a['articles']})
   if len(rr)<1000:break
  assert set(found)==set(a['articles']);return found
 def price(g):
  vs={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(vs)==1;v=next(iter(vs));assert v>0;return v
 def quote(cid,nms):
  raw=api('/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=nms,payment_type='cpm',placement_types=['combined']))
  mm={r['nm_id']:next(b['value']for b in r['bids']if b['currency']=='CNY'and b['type']=='combined')for r in raw['bids']};assert set(mm)==set(nms);return mm
 try:
  validate_identity(c,WB());cfg=api('/api/advert/v1/config');assert cfg['currency']=='CNY'and a['bid_minor']==1200 and a['funding_cny']==300 and a['bid_minor']%cfg['cpmStep']==0 and a['bid_minor']<=cfg['cpmMaxBid']and cfg['minTopUp']<=30000
  listing=api('/adv/v1/promotion/count');allids=sorted({n['advertId']for g in listing['adverts']for n in g['advert_list']});before=states(allids)
  assert not any(cp['settings']['name']==a['name']and cp['status']!=7 for cp in before.values()),'Matching campaign already exists; reconcile instead of create'
  nids=sorted(map(int,a['articles']));assert len(nids)==16
  pr=prices()
  for nm,g in pr.items():assert g['vendorCode']==a['articles'][nm];price(g)
  prs=dict(rows=[dict(nm_id=int(nm),article=g['vendorCode'],seller_price=price(g),size_ids=[s['sizeID']for s in g['sizes']])for nm,g in pr.items()],observed_at=stamp())
  chars={s['sizeID']:int(nm)for nm,g in pr.items()for s in g['sizes']};rawpub=api('/api/v3/stocks/2126188','POST',{'chrtIds':sorted(chars)},host='marketplace-api.wildberries.ru');seen={chars[r['chrtId']]for r in rawpub['stocks']};assert seen==set(nids)
  amounts={nm:sum(r['amount']for r in rawpub['stocks']if chars[r['chrtId']]==nm)for nm in nids}
  st=read_stock([p['article']for p in prs['rows']],'msk');assert st['coverage_complete']and st['cost_currency']=='CNY'
  old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');assert old['status']=='complete'and (datetime.now(timezone.utc)-datetime.fromisoformat(old['own']['observed_at'])).total_seconds()<86400
  models=model_rows(dict(products=old['own'],prices=prs,stock=st,fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  assert not models['missing']and set(models['rows'])==set(a['articles'])
  for nm,m in models['rows'].items():assert m['stock_free']>0 and amounts[int(nm)]>0 and m['expected_margin_before_ads_cny']>price(pr[nm])*.05,'Current availability/economics changed: '+a['articles'][nm]
  # Reference quotations cover all16, including454 and529, using their actual existing memberships.
  remaining=set(nids);quotes={}
  for cid in (40933588,41298169):
   cp=before[str(cid)];subset=sorted(remaining&{n['nm_id']for n in cp['nm_settings']})
   if subset:quotes.update(quote(cid,subset));remaining-=set(subset)
  assert not remaining and all(0<quotes[n]<=a['bid_minor']for n in nids),'Minimum above approved12CNY'
  e.update(config=cfg,before=before,prices_before=pr,preflight=dict(prices=prs,stock=st,published=rawpub,amounts=amounts,economics=models,minimums=quotes),preflight_completed_at=stamp());save()
  assert prices()==pr,'Concurrent seller price change'
  wallet=api('/adv/v1/balance');assert wallet['currency']=='CNY';source=0 if wallet.get('balance',0)>=300 else 1 if wallet.get('net',0)>=300 else None;assert source is not None,'Insufficient advertising wallet'
  live=api('/adv/v1/promotion/count');assert {n['advertId']for g in live['adverts']for n in g['advert_list']}==set(allids),'Concurrent campaign creation; refresh before launch'
  key,step,response=write('create','/adv/v2/seacat/save-ad',body=dict(name=a['name'],nms=nids,bid_type='unified',payment_type='cpm'))
  cid=response if type(response)is int else response.get('advertId');assert type(cid)is int and cid>0;e['campaign_id']=cid;save()
  def check(status,bids=False):
   cp=states([cid])[str(cid)];assert cp['id']==cid and cp['status']==status and cp['currency']=='CNY'and cp['bid_type']=='unified'and cp['settings']['payment_type']=='cpm'and cp['settings']['name']==a['name']
   assert {n['nm_id']for n in cp['nm_settings']}==set(nids)and len(cp['nm_settings'])==16 and all(n['subject']['id']==50 for n in cp['nm_settings'])
   assert cp['settings']['placements']==dict(search=True,recommendations=True),'Unified placement mismatch'
   if bids:
    for n in cp['nm_settings']:
     values=[v for k,v in n['bids_kopecks'].items()if k in('search','recommendations','combined')and v>0];assert values and all(v==1200 for v in values),'Unified bid readback mismatch'
   return cp
  draft=wait(lambda:check(4));e['draft']=draft;verified(key,step,draft)
  exact=quote(cid,nids);assert all(exact[n]<=1200 for n in nids);e['exact_minimums']=exact;save()
  body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':n,'bid_kopecks':1200,'placement':'combined'}for n in nids]}]}
  key,step,_=write('bids','/api/advert/v1/bids','PATCH',body);verified(key,step,wait(lambda:check(4,True)))
  assert budget(cid)==0
  key,step,_=write('deposit','/adv/v1/budget/deposit',body={'sum':300,'type':source},params={'id':cid})
  def funded():
   b=budget(cid);assert b==300;return b
  funded_amount=wait(funded);verified(key,step,{'campaign_id':cid,'before_budget':0,'after_budget':funded_amount,'amount_cny':300});e['funded_cny']=300;save()
  check(4,True);assert prices()==pr,'Price changed before start'
  key,step,_=write('start','/adv/v0/start','GET',params={'id':cid});after=wait(lambda:check(9,True));verified(key,step,after)
  receipt=ROOT+':campaign:'+str(cid);c.put(receipt,dict(status='verified',before=draft,after=after,funding_cny=300,verified_at=stamp(),execution_key=ROOT+':execution'))
  registry=c.get('china_agent:verified_campaign_state:v1')or{};registry[str(cid)]=receipt;c.put('china_agent:verified_campaign_state:v1',registry)
  tracking=c.get('china_agent:new_ad_tests:tracking:v1')or{'plans':{}}
  tracking.setdefault('plans',{})['owner-cpm16-20261204']=dict(status='active',campaign_ids=[cid],started_at=stamp(),execution_key=receipt,budget_cny=300,auto_topup=False,existing_reports=True,owner_review_before_removals=True,target_drr_pct=5,items=[dict(name=a['name'],payment_type='cpm',bid_type='unified',placements=['combined'],budget_cny=300,auto_topup=False,skus=[dict(nm_id=n,bid_minor=1200)for n in nids])],evaluation=dict(excluded_change_day='2026-12-04',first_full_day='2026-12-05',earliest_review='2026-12-06'),economics=models['rows'],comparison='Aggregate eachSKU across CPCandCPM and all-sourceorders. Typed direct, multicard,associated observed separately; no assumption of incrementality. Preserve overlapping campaigns by explicit owner decision.')
  c.put('china_agent:new_ad_tests:tracking:v1',tracking)
  finalold=states(allids);changed=[cid0 for cid0 in before if projection(before[cid0])!=projection(finalold[cid0])]
  e.update(status='verified',after=after,after_budget=budget(cid),prices_after=prices(),verified_at=stamp(),existing_campaign_changes_observed=changed,other_campaigns_unchanged=not changed,reporting_registered=True)
  e['prices_unchanged']=e['prices_after']==pr;save();assert e['prices_unchanged'],'Concurrent prices changed; reported accurately'
  # Save a fresh typed baseline after start. A missing new-campaign row is unknown, not zero.
  try:
   active=[int(k)for k,cp in finalold.items()if cp['status']in(9,11)]+[cid]
   raw=api('/api/advert/v4/fullstats',params={'advertIds':','.join(map(str,active)),'beginDate':'2026-12-04','endDate':'2026-12-04'});assert isinstance(raw.get('rows'),list)and all(r['currency']=='CNY'for r in raw['rows'])
   baseline=dict(status='complete',rows=raw['rows'],observed_at=stamp(),requested_campaign_ids=active,missing_campaign_ids=sorted(set(active)-{r['advertId']for r in raw['rows']}),wb_writes=0,telegram_calls=0,counter_basis='Cumulative attribution observed afterstart, not unique click/order cohorts; first report may omit newly started campaign')
   assert c.create(ROOT+':monitoring_baseline',baseline);e['baseline_key']=ROOT+':monitoring_baseline';save()
  except Exception as ex:e['baseline_error']=str(ex)[:180];save()
  print(json.dumps({k:e.get(k)for k in('status','campaign_id','funded_cny','after_budget','wb_writes','prices_unchanged','other_campaigns_unchanged','baseline_key','baseline_error')}))
 except Exception as ex:
  uncertain=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='uncertain'if uncertain else'partial'if e['wb_writes']else'blocked',reason=str(ex)[:250]or type(ex).__name__,completed_at=stamp());save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()