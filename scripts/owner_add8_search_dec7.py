"""One exact private owner package; no prices, stock, starts or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_add8_search:2026-12-07:v2'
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
  cid=a['campaign_id'];target=a['bid_kopecks'];wanted=a['items'];assert len(wanted)==3 and len({r['nm_id']for r in wanted})==3
  inv=ad('/adv/v1/promotion/count')
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|{cid})
  before=states(ids);cs=copy.deepcopy(before);cp=cs[str(cid)];pr=prices();bal=budgets([cid])
  assert cp['id']==cid and cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=True,recommendations=False)
  for it in wanted:
   g=pr[str(it['nm_id'])];assert g['vendorCode']==it['article'] and all(z['discountedPrice']==it['price_cny'] for z in g['sizes']),'Identity/price changed'
   m=member(cp,it['nm_id'])
   if m:assert m['bids_kopecks']['search']==target,'Already present at different bid; no overwrite'
  minimum=quote(cid,[it['nm_id']for it in wanted],'search');e.update(minimum_before=minimum,minimum_checked_at=stamp());save()
  assert set(minimum)=={it['nm_id']for it in wanted} and all(0<b<=target for b in minimum.values()),'Exact current minimum does not allow approved bid'
  pending=[it for it in wanted if member(cp,it['nm_id'])is None]
  assert len(cp['nm_settings'])+len(pending)<=50,'Campaign capacity'
  ms=read_stock([it['article']for it in wanted],'msk');assert ms['coverage_complete']and ms['cost_currency']=='CNY'
  sm={r['article']:r for r in ms['rows']};source=c.get(a['source_key']);assert source['status']=='complete'
  models={}
  for it in wanted:
   n=str(it['nm_id']);r=sm[it['article']];assert r['stock']-r['reserve']>0 and r['price']>0
   b=source['full_growth_inputs']['economics']['rows'][n];p=it['price_cny'];q=a['scenario_buyout']
   profit=q*(p*(1-(b['commission_pct']+b['tax_pct']+b['payment_reserve_pct'])/100)-r['price']/100)-b['logistics_cny']-.05*p
   assert profit/(q*p)>=.1,'Fresh scenario margin below10%'
   models[n]=dict(price=p,cogs=r['price']/100,scenario_buyout=q,profit_at_drr5_per_buyout=profit/q,scenario_margin=profit/(q*p),scenario_not_actual=True,historical_logistics=True)
  chars=[z['sizeID']for it in wanted for z in pr[str(it['nm_id'])]['sizes']]
  posted={}
  for wh in(2126188,2373413):posted[str(wh)]=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
  for it in wanted:
   chars_nm={z['sizeID']for z in pr[str(it['nm_id'])]['sizes']}
   assert sum(x['amount']for pp in posted.values()for x in pp['stocks']if x['chrtId']in chars_nm)>0,'No published stock'
  e.update(before=before,prices_before=pr,budget_before=bal,native_stock=ms,published_stock=posted,models=models,pending=pending,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state or price change'
  if pending:
   nms=[it['nm_id']for it in pending]
   k,j=txn('add3','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':cid,'nms':{'add':nms,'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    actual=states(ids)
    if all(member(actual[str(cid)],nm)for nm in nms):break
   assert all(member(actual[str(cid)],nm)for nm in nms),'Addition readback incomplete'
   check=copy.deepcopy(actual);check[str(cid)]['nm_settings']=[n for n in check[str(cid)]['nm_settings']if n['nm_id']not in nms]
   assert same(check,cs),'Unrelated advertising state changed'
   cs=actual;done(k,j,cs[str(cid)])
   added_min=quote(cid,nms,'search');e.update(minimum_after=added_min);save()
   assert set(added_min)==set(nms)and all(0<b<=target for b in added_min.values()),'Minimum changed after addition; stop'
   to_bid=[nm for nm in nms if member(cs[str(cid)],nm)['bids_kopecks']['search']!=target]
   if to_bid:
    expected=copy.deepcopy(cs)
    for nm in to_bid:member(expected[str(cid)],nm)['bids_kopecks']['search']=target
    k,j=txn('added-bids','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':target,'placement':'search'}for nm in to_bid]}]})
    cs=verify(expected);done(k,j,cs[str(cid)])
  final=verify(cs);time.sleep(2);again=verify(cs)
  assert prices()==pr,'Price changed externally'
  for it in wanted:assert member(again[str(cid)],it['nm_id'])['bids_kopecks']['search']==target
  key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=again[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(cid)]=key;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=again,items=[dict(it,status='verified'if it in pending else'already_done',bid_kopecks=target)for it in wanted],changed=len(pending),already_done=len(wanted)-len(pending),prices_unchanged=True,other_campaigns_unchanged=True,other_bids_unchanged=True,budget_after=budgets([cid]),verified_at=stamp());save()
  print(json.dumps(dict(status=e['status'],changed=e['changed'],already_done=e['already_done'],wb_writes=e['wb_writes'],verified_at=e['verified_at'],telegram_calls=0)))
 except Exception as ex:
  e.update(status='needs_readback'if e['wb_writes']else'blocked_before_write',reason=type(ex).__name__+': '+str(ex)[:220],stopped_at=stamp());save()
  raise RuntimeError('Stopped inspect private receipt never replay writes')from None
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
