"""One exact owner-approved clearance package. No stock, funding or Telegram calls."""
import copy,json,os,time
from datetime import datetime,timezone
from decimal import Decimal
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_expensive3_apply:2026-12-05:v1'
SOURCE='china_agent:owner_expensive5:2026-12-05:v1:collection'
def canonical(x):return json.loads(json.dumps(x))
def member(cp,nm):return next((r for r in cp['nm_settings']if r['nm_id']==nm),None)
def main():
 c=Cache();a=c.get(ROOT+':approval');old=c.get(SOURCE)
 def authority():
  assert a and a['execution_authorized']and a['owner_id']==5122667182 and c.get(ROOT+':approval')==a
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority();assert old['data']['prices']['data']
 if c.get(ROOT+':execution_v2'):print('Existing execution; inspect without replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,advertising_writes=0,stock_writes=0,funding_writes=0,moysklad_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution_v2',e)
 def save():c.put(ROOT+':execution_v2',canonical(e))
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and (p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/api/advert/v4/fullstats')or m=='POST'and p in('/api/advert/v1/bids/min','/api/advert/v2/budget'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p in('/api/v2/list/goods/filter','/api/v2/history/tasks','/api/v2/history/goods/task')or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  write=permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or read or write,'Transport outside exact approved scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('WB transport unavailable; no write replay')from None
   if r.status_code==429 and not permit and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   out=r.json()if r.content else None
   if host=='discounts-prices-api.wildberries.ru':assert not out.get('error');return out.get('data',out)
   return out
 def states(ids):
  out={}
  for start in range(0,len(ids),50):out.update({str(x['id']):x for x in api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def same(left,right):return {k:projection(v)for k,v in left.items()}=={k:projection(v)for k,v in right.items()}
 def prices(wanted):
  out={}
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['listGoods'];out.update({str(g['nmID']):g for g in rows if g['nmID']in wanted})
   if len(rows)<1000:break
  assert set(out)==set(map(str,wanted));return out
 def price(g):
  assert g['currencyIsoCode4217']=='CNY'and g['editableSizePrice']is False
  vals={Decimal(str(s['discountedPrice']))for s in g['sizes']};assert len(vals)==1;return next(iter(vals))
 def txn(label,host,path,method,body):
  nonlocal permit
  authority();k=ROOT+':step:'+label;s=dict(status='submitting',host=host,path=path,method=method,request=body,submitted_at=stamp())
  assert c.create(k,s),'Never replay submitted mutation';e['steps'][label]=k;save();permit=(host,method,path,body,None)
  try:
   e['wb_writes']+=1;e['price_writes'if label=='prices'else'advertising_writes']+=1;save();res=api(host,path,method,body);s.update(status='accepted',response=res);c.put(k,canonical(s));return k,s,res
  except Exception as ex:s.update(status='uncertain',reason=str(ex)[:180]);c.put(k,canonical(s));raise
  finally:permit=None
 def done(k,s,after):s.update(status='verified',after=after,verified_at=stamp());c.put(k,canonical(s))
 def verify(expected):
  for wait in(0,3,6,9,12):
   if wait:time.sleep(wait)
   got=states(list(map(int,expected)))
   if same(got,expected):return got
  raise ValueError('Campaign readback mismatch; no repeated write')
 try:
  validate_identity(c,WB())
  for attempt in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(10)
  assert leased,'Other advertising control busy'

  plan=[(41298169,1473243453,28,30),(40933588,1473243091,28,30),(42497529,1473243454,0,28)]
  assert a['plan']==[list(x)for x in plan]and a['telegram_send']is False
  listing=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({x['advertId']for g in listing['adverts']if g['status']in(4,9,11)for x in g['advert_list']})
  cs=states(ids);before=copy.deepcopy(cs);wanted={x[1]for x in plan};pr=prices(wanted);expected_prices={g['nmID']:g for g in old['data']['prices']['data']}
  for nm in wanted:
   assert pr[str(nm)]['vendorCode']==expected_prices[nm]['vendorCode']and price(pr[str(nm)])==price(expected_prices[nm]),'Price changed since approved test'
  native=read_stock([pr[str(nm)]['vendorCode']for nm in wanted],'msk');assert native['coverage_complete'];sr={r['article'].casefold():r for r in native['rows']}
  prs=dict(rows=[dict(nm_id=nm,article=pr[str(nm)]['vendorCode'],seller_price=float(price(pr[str(nm)])))for nm in wanted],observed_at=stamp())
  long=c.get('china_agent:owner_gaps15:2026-12-05:v1:live')
  def find_products(node):
   if isinstance(node,dict):
    if isinstance(node.get('data'),list)and all(isinstance(z,dict)and'nm_id'in z for z in node['data']):return node['data']
    for z in node.values():
     rows=find_products(z)
     if rows is not None:return rows
   return None
  own=dict(long['data']['own'],rows=[r for r in find_products(long['data']['products_attempt'])if r['nm_id']in wanted])
  assert {r['nm_id']for r in own['rows']}==wanted and own['period_from']=='2026-10-01'and own['period_to']=='2026-12-04'
  base=c.get('china_agent:advertising_full_growth:2026-12-05:v1:inputs')
  models=model_rows(dict(products=own,prices=prs,stock=native,fx=base['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  assert not models['missing']
  chars=[sz['sizeID']for nm in wanted for sz in pr[str(nm)]['sizes']];mapping={sz['sizeID']:nm for nm in wanted for sz in pr[str(nm)]['sizes']};pub={nm:0 for nm in wanted}
  for wh in(2126188,2373413):
   rr=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
   assert {r['chrtId']for r in rr['stocks']}<=set(chars)
   if wh==2126188:assert {r['chrtId']for r in rr['stocks']}==set(chars),'MSK published coverage incomplete'
   if wh==2373413:e['GUA_missing_size_ids_unknown']=sorted(set(chars)-{r['chrtId']for r in rr['stocks']})
   for r in rr['stocks']:pub[mapping[r['chrtId']]]+=r['amount']
  for nm in wanted:assert pub[nm]>0 and models['rows'][str(nm)]['stock_free']>0 and models['rows'][str(nm)]['expected_margin_before_ads_cny']>0,'Current positive economics/stock missing'
  for nm in wanted:
   mo=models['rows'][str(nm)]
   assert mo['sample_size']>=5 and not mo['buyout_fallback']and not mo['commission_policy_fallback']
   assert mo['expected_margin_before_ads_cny']>float(price(pr[str(nm)]))*.05,'Current model not positive at5% advertising reserve'
  quotes={};groups={};expected=copy.deepcopy(cs);skipped=[]
  for cid,nm,oldbid,target in plan:
   cp=cs[str(cid)];zone='recommendations'if cid==40933588 else'search'
   assert cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'
   assert cp['settings']['placements']==dict(search=zone=='search',recommendations=zone=='recommendations')
   actual=member(cp,nm)
   if oldbid:
    assert actual and actual['bids_kopecks'][zone]in(oldbid,target),'Concurrent existing bid changed'
   elif actual:
    assert actual['bids_kopecks'][zone]==target,'Existing addition differs from approval'
    skipped.append([cid,nm])
  def quote(cid,nm,zone):
   q=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=[nm],payment_type='cpc',placement_types=['recommendation'if zone=='recommendations'else'search']))
   quotes[str(cid)+':'+str(nm)]=q
   found=[b['value']for r in q['bids']if r['nm_id']==nm for b in r['bids']if b['type']==('recommendation'if zone=='recommendations'else'search')and b['currency']=='CNY']
   assert len(found)==1
   time.sleep(13)
   return found[0]
  assert quote(41298169,1473243453,'search')<=30
  assert quote(40933588,1473243091,'recommendations')<=30
  cp=cs['42497529'];NM=1473243454;CID=42497529
  assert cp['restrictions']['can_change_nms']
  minimum_pre=None
  if member(cp,NM):
   minimum_pre=quote(CID,NM,'search');assert minimum_pre<=28
  else:
   try:minimum_pre=quote(CID,NM,'search')
   except (AssertionError,KeyError):pass
   if minimum_pre is not None:assert minimum_pre<=28,'Exact new SKU minimum above approved28'
   if minimum_pre is None:
    peer=next(n for n in cp['nm_settings']if n['subject']['id']==50)
    assert quote(CID,peer['nm_id'],'search')<=28,'Reference category minimum above28'
  cash=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',dict(advertIds=[40933588,41298169,42497529]))
  assert all(r['total']>0 and r['currency']=='CNY'for r in cash['adverts'])and len(cash['adverts'])==3,'No funded test campaign'
  stats=api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':'40933588,41298169,42497529','beginDate':'2026-12-05','endDate':'2026-12-05'})
  e.update(before=before,prices_before=pr,native_stock=native,published_stock=pub,models=models,minima=quotes,typed_baseline=stats,budget_before=cash,already_done=skipped,preflight_completed_at=stamp(),manual_test_caveats=a['manual_test_caveats']);save()
  assert same(states(ids),cs)and prices(wanted)==pr,'Concurrent state/price change'
  if not member(cp,NM):
   body={'nms':[{'advert_id':CID,'nms':{'add':[NM],'delete':[]}}]}
   k,st,_=txn('add552','advert-api.wildberries.ru','/adv/v0/auction/nms','PATCH',body)
   added=None
   for wait in(1,3,6,9):
    time.sleep(wait);got=states(ids)
    if member(got[str(CID)],NM):added=got;break
   assert added is not None,'Addition not observed; no replay'
   stripped=copy.deepcopy(added);stripped[str(CID)]['nm_settings']=[n for n in stripped[str(CID)]['nm_settings']if n['nm_id']!=NM]
   assert same(stripped,before),'Unexpected other change during addition'
   cs=added;expected=copy.deepcopy(added);done(k,st,added[str(CID)])
   try:
    exact=quote(CID,NM,'search');assert 0<exact<=28,'New member exact minimum above28'
   except Exception:
    # Roll back only our newly added member if its exact minimum cannot support approved bid.
    assert same(states(ids),cs),'Concurrent change prevents isolated rollback'
    rollback={'nms':[{'advert_id':CID,'nms':{'add':[],'delete':[NM]}}]}
    kr,sr,_=txn('rollback552','advert-api.wildberries.ru','/adv/v0/auction/nms','PATCH',rollback)
    gone=verify(before);done(kr,sr,gone[str(CID)])
    raise ValueError('552 minimum not verified; own isolated addition rolled back, existing bids unchanged')
  for cid,nm,oldbid,target in plan:
   zone='recommendations'if cid==40933588 else'search'
   actual=member(cs[str(cid)],nm);assert actual
   if actual['bids_kopecks'][zone]!=target:
    groups.setdefault(cid,[]).append(dict(nm_id=nm,bid_kopecks=target,placement=zone))
    member(expected[str(cid)],nm)['bids_kopecks'][zone]=target
  e.update(minima=quotes,after_addition=cs);save()
  assert same(states(ids),cs)and prices(wanted)==pr,'Concurrent change before exact bids'
  if groups:
   body=dict(bids=[dict(advert_id=cid,nm_bids=rows)for cid,rows in sorted(groups.items())])
   k,st,_=txn('bids','advert-api.wildberries.ru','/api/advert/v1/bids','PATCH',body)
   cs=verify(expected);done(k,st,cs)
  final=states(ids);pa=prices(wanted);assert same(final,expected)and pa==pr
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in sorted({p[0]for p in plan}):
   receipt=ROOT+':campaign:'+str(cid);c.put(receipt,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution_v2'));reg[str(cid)]=receipt
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=final,prices_after=pa,other_campaigns_and_prices_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status=e['status'],wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()

