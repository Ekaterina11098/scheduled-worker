"""Exact approved CPM change for14 members of42499736; preserve0/578 and all other WB state."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_cpm14_raise:2026-12-04:v1'
CID=42499736
KEEP={1473243891,1473244358}
def canon(x):return json.loads(json.dumps(x))
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['execution_authorized']and a['owner_id']==5122667182 and c.get(ROOT+':approval')==a
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; no write replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,stock_writes=0,funding_writes=0,moysklad_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',canon(e))
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/api/advert/v1/config','/api/advert/v4/fullstats')or m=='POST'and p in('/api/advert/v1/bids/min','/api/advert/v2/budget'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2126188'
  write=u.hostname=='advert-api.wildberries.ru'and m=='PATCH'and p=='/api/advert/v1/bids'and permit==kw.get('json')and permit is not None
  assert private or read or write,'Transport outside approved14bid scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None,host='advert-api.wildberries.ru'):
  time.sleep(1)
  for attempt in range(1 if permit is not None else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('WB transport unavailable; no write replay')from None
   if r.status_code==429 and permit is None and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def states(ids):
  out={}
  for start in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(left,right):return {k:projection(v)for k,v in left.items()}=={k:projection(v)for k,v in right.items()}
 def prices():
  found={}
  for off in range(0,10000,1000):
   rr=api('/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];found.update({str(g['nmID']):g for g in rr if str(g['nmID'])in a['articles']})
   if len(rr)<1000:break
  assert set(found)==set(a['articles']);return found
 def price(g):
  vals={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(vals)==1;v=next(iter(vals));assert v>0;return v
 def budget():
  rows=api('/api/advert/v2/budget','POST',{'advertIds':[CID]})['adverts'];assert len(rows)==1 and rows[0]['advertId']==CID and rows[0]['currency']=='CNY';return rows[0]['total']
 try:
  validate_identity(c,WB())
  for attempt in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(10)
  assert leased,'Other advertising control busy; no write'
  ids=sorted({n['advertId']for g in api('/adv/v1/promotion/count')['adverts']if g['status']in(9,11)for n in g['advert_list']}|{CID});before=states(ids);cp=before[str(CID)]
  nids=set(map(int,a['articles']));assert len(nids)==16 and KEEP<nids
  assert cp['status']==9 and cp['currency']=='CNY'and cp['bid_type']=='unified'and cp['settings']['payment_type']=='cpm'and cp['settings']['placements']==dict(search=True,recommendations=True)
  assert len(cp['nm_settings'])==16 and {n['nm_id']for n in cp['nm_settings']}==nids
  ready=[]
  for n in cp['nm_settings']:
   assert n['subject']['id']==50
   bids=[v for k,v in n['bids_kopecks'].items()if k in('search','recommendations','combined')and v>0];assert bids and len(set(bids))==1
   if n['nm_id']in KEEP:assert bids[0]==1200,'Protected0/578 changed; no overwrite'
   else:
    assert bids[0]in(1200,1400),'Bid differs from approved baseline'
    if bids[0]!=1400:ready.append(n['nm_id'])
  cfg=api('/api/advert/v1/config');assert cfg['currency']=='CNY'and 1400%cfg['cpmStep']==0 and 1400<=cfg['cpmMaxBid']
  pr=prices()
  for nm,g in pr.items():assert g['vendorCode']==a['articles'][nm];price(g)
  prs=dict(rows=[dict(nm_id=int(nm),article=g['vendorCode'],seller_price=price(g))for nm,g in pr.items()],observed_at=stamp())
  chars={s['sizeID']:int(nm)for nm,g in pr.items()for s in g['sizes']};published=api('/api/v3/stocks/2126188','POST',{'chrtIds':sorted(chars)},host='marketplace-api.wildberries.ru');seen={chars[r['chrtId']]for r in published['stocks']};assert seen==nids
  amounts={nm:sum(r['amount']for r in published['stocks']if chars[r['chrtId']]==nm)for nm in nids}
  stock=read_stock(list(a['articles'].values()),'msk');assert stock['coverage_complete']and stock['cost_currency']=='CNY'
  own=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');assert own['status']=='complete'and (datetime.now(timezone.utc)-datetime.fromisoformat(own['own']['observed_at'])).total_seconds()<86400
  models=model_rows(dict(products=own['own'],prices=prs,stock=stock,fx=own['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  assert not models['missing']and set(models['rows'])==set(a['articles'])
  for nm in nids-KEEP:
   m=models['rows'][str(nm)];assert m['stock_free']>0 and amounts[nm]>0 and m['expected_margin_before_ads_cny']>price(pr[str(nm)])*.05,'Current economics/availability changed: '+str(nm)
  quotes=api('/api/advert/v1/bids/min','POST',dict(advert_id=CID,nm_ids=sorted(nids-KEEP),payment_type='cpm',placement_types=['combined']))
  minima={r['nm_id']:next(b['value']for b in r['bids']if b['type']=='combined'and b['currency']=='CNY')for r in quotes['bids']};assert set(minima)==nids-KEEP and all(0<v<=1400 for v in minima.values())
  stats=api('/api/advert/v4/fullstats',params={'advertIds':str(CID),'beginDate':'2026-12-04','endDate':'2026-12-04'});assert isinstance(stats.get('rows'),list)and all(r['currency']=='CNY'and r['advertId']==CID for r in stats['rows'])
  e.update(before=before,prices_before=pr,budget_before=budget(),preflight=dict(config=cfg,published=published,stock=stock,prices=prs,economics=models,minimums=minima,stats=stats,observed_at=stamp()),already_at_target=sorted((nids-KEEP)-set(ready)),ready=sorted(ready));save()
  assert same(states(ids),before)and prices()==pr,'Concurrent state change before mutation'
  expected=copy.deepcopy(before)
  for n in expected[str(CID)]['nm_settings']:
   if n['nm_id']in ready:
    for zone in ('search','recommendations','combined'):
     if n['bids_kopecks'].get(zone,0)>0:n['bids_kopecks'][zone]=1400
  if ready:
   authority();body={'bids':[{'advert_id':CID,'nm_bids':[{'nm_id':nm,'bid_kopecks':1400,'placement':'combined'}for nm in sorted(ready)]}]};key=ROOT+':step:bids';step=dict(status='submitting',request=body,submitted_at=stamp());assert c.create(key,step),'Never replay submitted mutation';e['steps']['bids']=key;save();permit=body
   try:e['wb_writes']+=1;save();response=api('/api/advert/v1/bids','PATCH',body);step.update(status='accepted',response=response);c.put(key,canon(step))
   except Exception as ex:step.update(status='uncertain',reason=str(ex)[:180]);c.put(key,canon(step));raise
   finally:permit=None
  for wait in(0,3,6,9,12):
   if wait:time.sleep(wait)
   after=states(ids)
   if same(after,expected):break
  assert same(after,expected),'Readback mismatch; no repeated write'
  e.update(after=after[str(CID)],other_campaigns_unchanged=all(projection(before[cid])==projection(after[cid])for cid in before if cid!=str(CID)),prices_after=prices(),budget_after=budget(),verified_at=stamp())
  e['prices_unchanged']=e['prices_after']==pr;assert e['prices_unchanged']and e['other_campaigns_unchanged']
  if ready:step.update(status='verified',after=after[str(CID)],verified_at=e['verified_at']);c.put(key,canon(step))
  receipt=ROOT+':campaign:'+str(CID);c.put(receipt,dict(status='verified',before=before[str(CID)],after=after[str(CID)],verified_at=e['verified_at'],execution_key=ROOT+':execution'));reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=receipt;c.put('china_agent:verified_campaign_state:v1',reg)
  tracking=c.get('china_agent:new_ad_tests:tracking:v1')or{'plans':{}};plan=tracking['plans']['owner-cpm16-20261204'];plan.setdefault('bid_changes',[]).append(dict(verified_at=e['verified_at'],execution_key=ROOT+':execution',targets={str(n):1200 if n in KEEP else 1400 for n in sorted(nids)},baseline_key=ROOT+':execution'));plan['last_bid_change_at']=e['verified_at'];plan['latest_execution_key']=receipt
  for item in plan['items']:
   for sku in item['skus']:sku['bid_minor']=1200 if sku['nm_id']in KEEP else 1400
  c.put('china_agent:new_ad_tests:tracking:v1',tracking)
  e.update(status='verified',budget_writes=0,protected_bid_minor=1200,target_bid_minor=1400,changed_count=len(ready));save();print(json.dumps({k:e[k]for k in('status','wb_writes','changed_count','prices_unchanged','other_campaigns_unchanged','telegram_calls')}))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values());e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:230],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()

