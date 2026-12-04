"""Conditional owner-approved2SKU search test, fresh China model at5%ads. No prices/funding/TG."""
import copy,json,os,time,math
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_samanta_search:2026-12-04:v3'
CID=42497529
SOURCE_CID=42404474
NMS={2361542982:'366-SamantaBag-black',2361543285:'367-SamantaBag-coffee'}
def canon(x):return json.loads(json.dumps(x))
def member(cp,nm):return next((r for r in cp['nm_settings']if r['nm_id']==nm),None)
def main():
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['execution_authorized']and a['owner_id']==5122667182 and c.get(ROOT+':approval')==a
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution; inspect without replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,stock_writes=0,funding_writes=0,moysklad_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',canon(e))
 original=requests.sessions.Session.request;permit=None;leased=False;lastquote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/api/advert/v1/config','/api/advert/v4/fullstats')or m=='POST'and p in('/api/advert/v1/bids/min','/api/advert/v2/budget'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2373413'or u.hostname=='content-api.wildberries.ru'and m=='POST'and p=='/content/v2/get/cards/list'
  write=u.hostname=='advert-api.wildberries.ru'and permit==(m,p,kw.get('json'))
  assert private or read or write,'Transport outside approved2SKU scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal lastquote
  delay=max(0,13-(time.monotonic()-lastquote))if path=='/api/advert/v1/bids/min'else 1
  if delay:time.sleep(delay)
  if path=='/api/advert/v1/bids/min':lastquote=time.monotonic()
  for attempt in range(1 if permit is not None else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if permit is None and attempt<2:time.sleep(5);continue
    raise ValueError('Transport unavailable; no write replay')from None
   if r.status_code==429 and permit is None and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def states(ids):
  out={}
  for start in range(0,len(ids),50):out.update({str(x['id']):x for x in api('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(left,right):return {k:projection(v)for k,v in left.items()}=={k:projection(v)for k,v in right.items()}
 def prices(wanted):
  found={}
  for off in range(0,10000,1000):
   rr=api('/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];found.update({str(g['nmID']):g for g in rr if g['nmID']in wanted})
   if len(rr)<1000:break
  assert set(found)==set(map(str,wanted));return found
 def price(g):
  vals={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(vals)==1;v=next(iter(vals));assert v>0;return v
 def quote(cid,nms):
  raw=api('/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=sorted(nms),payment_type='cpc',placement_types=['search']))
  result={r['nm_id']:next(b['value']for b in r['bids']if b['currency']=='CNY'and b['type']=='search')for r in raw['bids']};assert set(result)==set(nms);return result
 def txn(label,path,body):
  nonlocal permit
  authority();k=ROOT+':step:'+label;s=dict(status='submitting',request=body,submitted_at=stamp());assert c.create(k,s),'Never replay submitted mutation';e['steps'][label]=k;save();permit=('PATCH',path,body)
  try:e['wb_writes']+=1;save();res=api(path,'PATCH',body);s.update(status='accepted',response=res);c.put(k,canon(s));return k,s
  except Exception as ex:s.update(status='uncertain',reason=str(ex)[:180]);c.put(k,canon(s));raise
  finally:permit=None
 def done(k,s,after):s.update(status='verified',after=after,verified_at=stamp());c.put(k,canon(s))
 def verify(keep,expected_nms,check_bids=True):
  for delay in(0,3,6,9,12):
   if delay:time.sleep(delay)
   got=states(ids);target=got[str(CID)];oldtarget=keep[str(CID)]
   current={n['nm_id']:n for n in target['nm_settings']};oldmembers={n['nm_id']:n for n in oldtarget['nm_settings']}
   oldproj=projection(oldtarget);newproj=projection(target);oldproj.pop('nm_settings');newproj.pop('nm_settings')
   if oldproj!=newproj or set(current)!=expected_nms:continue
   if any(current[nm]!=n for nm,n in oldmembers.items()if nm not in NMS):continue
   if any(projection(got[cid])!=projection(keep[cid])for cid in keep if cid!=str(CID)):continue
   if any(current[nm]['subject']['id']!=50 for nm in NMS):continue
   if check_bids and any(current[nm]['bids_kopecks']['search']!=28 or current[nm]['bids_kopecks'].get('recommendations',0)!=0 for nm in NMS):continue
   return got
  raise ValueError('Exact campaign readback mismatch; no repeated write')
 try:
  validate_identity(c,WB())
  for attempt in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(10)
  assert leased,'Other advertising control busy; no write'
  ids=sorted({n['advertId']for g in api('/adv/v1/promotion/count')['adverts']if g['status']in(9,11)for n in g['advert_list']}|{CID,SOURCE_CID});before=states(ids);cp=before[str(CID)]
  assert cp['status']==9 and cp['currency']=='CNY'and cp['bid_type']=='manual'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=True,recommendations=False)
  assert cp['restrictions']['can_change_nms']and all(n['subject']['id']==50 for n in cp['nm_settings'])
  missing=set(NMS)-{n['nm_id']for n in cp['nm_settings']};assert len(cp['nm_settings'])+len(missing)<=50
  for nm in NMS:
   n=member(cp,nm)
   if n:assert n['bids_kopecks']['search']==28 and n['bids_kopecks'].get('recommendations',0)==0,'Already present at different bid; no overwrite'
   assert member(before[str(SOURCE_CID)],nm),'Source category membership missing'
  wanted={n['nm_id']for n in cp['nm_settings']}|set(NMS);pr=prices(wanted)
  for nm,art in NMS.items():assert pr[str(nm)]['vendorCode']==art and price(pr[str(nm)])==551,'Approved price changed'
  chars={s['sizeID']:nm for nm in NMS for s in pr[str(nm)]['sizes']};published=api('/api/v3/stocks/2373413','POST',{'chrtIds':sorted(chars)},host='marketplace-api.wildberries.ru');assert {chars[r['chrtId']]for r in published['stocks']}==set(NMS)
  amounts={nm:sum(r['amount']for r in published['stocks']if chars[r['chrtId']]==nm)for nm in NMS};stock=read_stock(list(NMS.values()),'guangzhou');assert stock['warehouse_id']=='2233c6a7-d906-11f1-0a80-197e004df0d2'and stock['coverage_complete']and stock['cost_currency']=='CNY';st={r['article']:r for r in stock['rows']}
  cards={}
  for nm in NMS:
   raw=api('/content/v2/get/cards/list','POST',dict(settings=dict(cursor=dict(limit=100),filter=dict(textSearch=str(nm),withPhoto=-1))),host='content-api.wildberries.ru');found=[r for r in raw.get('cards',[])if r['nmID']==nm and r['vendorCode']==NMS[nm]]
   if len(found)!=1:
    barcodes=[r['sku']for r in published['stocks']if chars[r['chrtId']]==nm]
    for barcode in barcodes:
     raw=api('/content/v2/get/cards/list','POST',dict(settings=dict(cursor=dict(limit=100),filter=dict(textSearch=barcode,withPhoto=-1))),host='content-api.wildberries.ru');found=[r for r in raw.get('cards',[])if r['nmID']==nm and r['vendorCode']==NMS[nm]]
     if len(found)==1:break
   if len(found)==1:cards[nm]={k:found[0][k]for k in('nmID','vendorCode','dimensions')}
  if set(cards)!=set(NMS):
   cursor={'limit':100}
   for page in range(20):
    raw=api('/content/v2/get/cards/list','POST',{'settings':{'cursor':cursor,'filter':{'withPhoto':-1}}},host='content-api.wildberries.ru')
    for r in raw.get('cards',[]):
     if r['nmID']in NMS and r['vendorCode']==NMS[r['nmID']]:cards[r['nmID']]={k:r[k]for k in('nmID','vendorCode','dimensions')}
    if set(cards)==set(NMS):break
    cc=raw.get('cursor',{})
    if cc.get('total',0)<100:break
    cursor={'limit':100,'updatedAt':cc['updatedAt'],'nmID':cc['nmID']}
  assert set(cards)==set(NMS),'Exact live card dimensions missing after alternate read'
  route=c.get('china_agent:campaign_economics_routes:v1')['campaigns']['41779660'];assert route['warehouse_id']==stock['warehouse_id']and route['published_warehouse_id']==2373413 and route['planned_buyout']==.4 and route['tariff_cny_per_kg']==43 and route['tariff_fixed_cny']==8
  models={}
  for nm,art in NMS.items():
   d=cards[nm]['dimensions'];weight=d['weightBrutto'];dims=[d[k]for k in('length','width','height')];assert 0<weight<10 and all(0<x<200 for x in dims)
   first=math.ceil(weight*10-1e-9)/10*43+8;retry=math.ceil(8+2*(math.prod(dims)/1000-1));q=.4;cost=st[art]['price']/100;free=st[art]['stock']-st[art]['reserve'];p=price(pr[str(nm)]);log=q*first+(1-q)*retry;reserve=p*.05;before_ads=q*(p*.72-cost)-log;profit=before_ads-reserve
   models[str(nm)]=dict(article=art,seller_price_cny=p,cogs_cny=cost,stock_free=free,published_stock=amounts[nm],weight_kg=weight,dimensions_cm=dims,commission_pct=20,tax_pct=5,payment_reserve_pct=3,planned_buyout=q,buyout_basis='Owner calculator scenario; not completed own cohort',first_delivery_cny=first,msk_retry_cny=retry,logistics_per_created_order_cny=log,ad_reserve_cny=reserve,profit_at_drr5_per_created_order_cny=profit,max_ads_drr_pct=before_ads/p*100,required_click_to_order_pct=28/100/reserve*100,max_clicks_per_order=reserve/(28/100),actual_search_drr_pct=None,preliminary=True,unknown_shared_reverse_costs=True,source_ref='china_agent:shared_memory:v1:work:note:dec4-promotion-remaining10-economics',warehouse_role='guangzhou',published_warehouse_id=2373413)
   assert cost>0 and free>0 and amounts[nm]>0 and profit>0,'Current scenario at5% does not pass'
  cfg=api('/api/advert/v1/config');assert cfg['currency']=='CNY'and 28%cfg['cpcStep']==0
  source_min=quote(SOURCE_CID,set(NMS));assert all(v<=28 for v in source_min.values()),'Exact SKU minimum exceeds.28'
  ref=next(n['nm_id']for n in cp['nm_settings']if n['subject']['id']==50);reference_min=quote(CID,{ref});assert reference_min[ref]<=28
  stats=api('/api/advert/v4/fullstats',params={'advertIds':str(CID)+','+str(SOURCE_CID),'beginDate':'2026-12-04','endDate':'2026-12-04'});budget=api('/api/advert/v2/budget','POST',{'advertIds':[CID]});assert budget['adverts'][0]['currency']=='CNY'and budget['adverts'][0]['total']>0
  e.update(before=before,prices_before=pr,models=models,stock=stock,published=published,cards=cards,source_minimums=source_min,reference_minimums=reference_min,stats_before=stats,budget_before=budget,already_present=sorted(set(NMS)-missing),preflight_completed_at=stamp());save()
  assert same(states(ids),before)and prices(wanted)==pr,'Concurrent state change'
  expected_nms={n['nm_id']for n in cp['nm_settings']}|set(NMS)
  if missing:
   k,s=txn('add','/adv/v0/auction/nms',{'nms':[{'advert_id':CID,'nms':{'add':sorted(missing),'delete':[]}}]});afteradd=verify(before,expected_nms,False);done(k,s,afteradd[str(CID)])
  else:afteradd=before
  exact=quote(CID,set(NMS));e['exact_minimums']=exact;save();assert all(v<=28 for v in exact.values()),'Post-add minimum above approved.28; no higher bid authorized'
  adjust=[nm for nm in NMS if member(afteradd[str(CID)],nm)['bids_kopecks']['search']!=28]
  if adjust:
   assert set(adjust)<=missing and same(states(ids),afteradd)
   k,s=txn('bids','/api/advert/v1/bids',{'bids':[{'advert_id':CID,'nm_bids':[{'nm_id':nm,'bid_kopecks':28,'placement':'search'}for nm in sorted(adjust)]}]});after=verify(before,expected_nms);done(k,s,after[str(CID)])
  else:after=verify(before,expected_nms)
  e.update(after=after[str(CID)],prices_after=prices(wanted),budget_after=api('/api/advert/v2/budget','POST',{'advertIds':[CID]}),verified_at=stamp());e['prices_unchanged']=e['prices_after']==pr;e['other_campaigns_unchanged']=all(projection(before[cid])==projection(after[cid])for cid in before if cid!=str(CID));assert e['prices_unchanged']and e['other_campaigns_unchanged']
  receipt=ROOT+':campaign:'+str(CID);c.put(receipt,dict(status='verified',before=before[str(CID)],after=after[str(CID)],verified_at=e['verified_at'],execution_key=ROOT+':execution',economics=models));reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=receipt;c.put('china_agent:verified_campaign_state:v1',reg)
  tracking=c.get('china_agent:new_ad_tests:tracking:v1')or{'plans':{}};tracking['plans']['owner-samanta-search-20261204']=dict(status='active',campaign_ids=[CID],started_at=e['verified_at'],execution_key=receipt,existing_reports=True,auto_topup=False,price_changes=False,economics=models,baseline_key=ROOT+':execution',items=[dict(name='366/367 search launch test',payment_type='cpc',bid_type='manual',placements=['search'],skus=[dict(nm_id=nm,bid_minor=28,warehouse_role='guangzhou',published_warehouse_id=2373413)for nm in sorted(NMS)])],evaluation=dict(excluded_change_day='2026-12-04',first_full_day='2026-12-05',earliest_review='2026-12-06'),comparison='Aggregate SKU across retained recommendations and new search; actual DRR unknown until orders',target_drr_pct=5);c.put('china_agent:new_ad_tests:tracking:v1',tracking)
  e.update(status='verified',added_count=len(missing),bid_adjustments=len(adjust),actual_drr_not_yet_established=True);save();print(json.dumps({k:e[k]for k in('status','wb_writes','added_count','bid_adjustments','prices_unchanged','other_campaigns_unchanged','telegram_calls')}))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values());e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:230],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()

