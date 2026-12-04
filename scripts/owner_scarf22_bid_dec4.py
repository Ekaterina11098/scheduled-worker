"""One owner-approved recommendation bid. No other business writes or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_scarf22_bid:2026-12-04:v2'
CID=40964981
NM=1560345286
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized'] and a['campaign_id']==CID and a['nm_id']==NM and a['bid_minor']==22 and a['telegram_send'] is False
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; read without replay');return
 e=dict(status='preflight',created_at=stamp(),wb_writes=0,telegram_calls=0,price_writes=0,funding_writes=0);assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/') and (p.endswith('/telegram_api_cache') and m in('GET','POST','PATCH') or m=='GET' and p.rsplit('/',1)[-1] in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='api.moysklad.ru' and m=='GET' or u.hostname=='advert-api.wildberries.ru' and (m=='GET' and p in('/api/advert/v2/adverts','/api/advert/v1/config','/api/advert/v4/fullstats') or m=='POST' and p in('/api/advert/v1/bids/min','/api/advert/v2/budget')) or u.hostname=='discounts-prices-api.wildberries.ru' and m=='GET' and p=='/api/v2/list/goods/filter' or u.hostname=='marketplace-api.wildberries.ru' and m=='POST' and p=='/api/v3/stocks/2126188'
  write=u.hostname=='advert-api.wildberries.ru' and permit==(m,p,kw.get('json'))
  assert private or read or write,'Transport outside one approved bid';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None,host='advert-api.wildberries.ru'):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('Transport unavailable; no mutation replay') from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json() if r.content else None
 def state():
  rows=api('/api/advert/v2/adverts',params={'ids':str(CID)})['adverts'];assert len(rows)==1 and rows[0]['id']==CID;return rows[0]
 def prices(wanted):
  found={}
  for off in range(0,10000,1000):
   rows=api('/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];found.update({str(g['nmID']):g for g in rows if g['nmID'] in wanted})
   if len(rows)<1000:break
  assert set(found)==set(map(str,wanted));return found
 try:
  validate_identity(c,WB())
  for attempt in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(10)
  assert leased,'Other advertising control busy; no write'
  before=state();members={n['nm_id']:n for n in before['nm_settings']};assert NM in members and 1560345285 in members
  assert before['status']==9 and before['currency']=='CNY' and before['bid_type']=='manual' and before['settings']['payment_type']=='cpc' and before['settings']['placements']==dict(search=False,recommendations=True)
  current=members[NM]['bids_kopecks']['recommendations'];assert current in(20,22),'Current bid differs from approved source or target'
  assert members[1560345285]['bids_kopecks']['recommendations']==18,'21 changed; do not overwrite'
  pr=prices(set(members));g=pr[str(NM)];assert g['vendorCode']=='22-FurBigScarf-redrice' and g['currencyIsoCode4217']=='CNY' and {s['discountedPrice'] for s in g['sizes']}=={129}
  chars=[s['sizeID'] for s in g['sizes']];pub=api('/api/v3/stocks/2126188','POST',{'chrtIds':chars},host='marketplace-api.wildberries.ru');assert sum(r['amount'] for r in pub['stocks'] if r['chrtId'] in chars)>0
  stock=read_stock(['22-FurBigScarf-redrice'],'msk');assert stock['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a' and stock['coverage_complete'] and stock['cost_currency']=='CNY'
  own=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');assert (datetime.now(timezone.utc)-datetime.fromisoformat(own['own']['observed_at'])).total_seconds()<86400
  models=model_rows(dict(products=own['own'],prices=dict(rows=[dict(nm_id=NM,article=g['vendorCode'],seller_price=129)],observed_at=stamp()),stock=stock,fx=own['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  assert not models['missing'];model=models['rows'][str(NM)];assert model['stock_free']>0 and not model['buyout_fallback'] and model['expected_margin_before_ads_cny']>129*.05
  cfg=api('/api/advert/v1/config');assert cfg['currency']=='CNY' and 22%cfg['cpcStep']==0
  minimum=api('/api/advert/v1/bids/min','POST',dict(advert_id=CID,nm_ids=[NM],payment_type='cpc',placement_types=['recommendation']));assert next(b['value'] for r in minimum['bids'] if r['nm_id']==NM for b in r['bids'] if b['currency']=='CNY' and b['type']=='recommendation')<=22
  budget=api('/api/advert/v2/budget','POST',{'advertIds':[CID]});assert budget['adverts'][0]['currency']=='CNY' and budget['adverts'][0]['total']>0
  baseline=api('/api/advert/v4/fullstats',params={'advertIds':str(CID),'beginDate':'2026-12-04','endDate':'2026-12-04'})
  e.update(before=before,prices_before=pr,published=pub,stock=stock,model=model,minimum=minimum,config=cfg,budget_before=budget,baseline=baseline,preflight_completed_at=stamp(),actual_drr_not_established=True);save()
  authority();assert projection(state())==projection(before) and prices(set(members))==pr,'Concurrent state change'
  expected=copy.deepcopy(before)
  for n in expected['nm_settings']:
   if n['nm_id']==NM:n['bids_kopecks']['recommendations']=22
  if current!=22:
   body={'bids':[{'advert_id':CID,'nm_bids':[{'nm_id':NM,'bid_kopecks':22,'placement':'recommendations'}]}]};step=dict(status='submitting',request=body,submitted_at=stamp());assert c.create(ROOT+':step:bid22',step)
   e.update(wb_writes=1,status='submitting');save();permit=('PATCH','/api/advert/v1/bids',body)
   try:response=api('/api/advert/v1/bids','PATCH',body)
   finally:permit=None
   step.update(status='accepted',response=response);c.put(ROOT+':step:bid22',step)
  else:e['already_done']=True
  after=None
  for delay in(0,3,6,9,12):
   if delay:time.sleep(delay)
   got=state()
   if projection(got)==projection(expected):after=got;break
  assert after is not None,'Readback mismatch; no repeated write'
  pa=prices(set(members));assert pa==pr,'Price changed concurrently'
  e.update(status='verified',after=after,prices_after=pa,prices_unchanged=True,other_campaign_settings_unchanged=True,verified_at=stamp());save()
  receipt=ROOT+':campaign:'+str(CID);c.put(receipt,dict(status='verified',before=before,after=after,verified_at=e['verified_at'],execution_key=ROOT+':execution'))
  reg=c.get('china_agent:verified_campaign_state:v1') or {};reg[str(CID)]=receipt;c.put('china_agent:verified_campaign_state:v1',reg)
  if current!=22:step.update(status='verified',after=after,verified_at=e['verified_at']);c.put(ROOT+':step:bid22',step)
  print(json.dumps(dict(status=e['status'],wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:
  e.update(status='needs_readback' if e['wb_writes'] else 'blocked',reason=type(ex).__name__+': '+str(ex)[:220],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()

