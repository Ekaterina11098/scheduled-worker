"""One exact owner-approved clearance package. No stock, funding or Telegram calls."""
import copy,json,os,time
from datetime import datetime,timezone
from decimal import Decimal
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_panamas_scarves_apply:2026-12-04:v2'
SOURCE='china_agent:owner_panamas_scarves:2026-12-04:v1:collection'
def canonical(x):return json.loads(json.dumps(x))
def member(cp,nm):return next((r for r in cp['nm_settings']if r['nm_id']==nm),None)
def main():
 c=Cache();a=c.get(ROOT+':approval');old=c.get(SOURCE)
 def authority():
  assert a and a['execution_authorized']and a['owner_id']==5122667182 and c.get(ROOT+':approval')==a
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority();assert old['status']=='complete'
 if c.get(ROOT+':execution'):print('Existing execution; inspect without replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,advertising_writes=0,stock_writes=0,funding_writes=0,moysklad_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',canonical(e))
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and (p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config')or m=='POST'and p=='/api/advert/v1/bids/min')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p in('/api/v2/list/goods/filter','/api/v2/history/tasks','/api/v2/history/goods/task')or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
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
  assert leased,'Advertising control busy; no write'
  listing=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({x['advertId']for g in listing['adverts']if g['status']in(9,11)for x in g['advert_list']}|{40945478,40964981,41325622})
  cs=states(ids);before=copy.deepcopy(cs);cfg=api('advert-api.wildberries.ru','/api/advert/v1/config');assert cfg['currency']=='CNY'
  wanted={g['nmID']for g in old['data']['prices']['rows']};pr=prices(wanted);baseline={str(g['nmID']):g for g in old['data']['prices']['rows']}
  chars=sorted({s['sizeID']for g in pr.values()for s in g['sizes']});pub={str(wh):api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})['stocks']for wh in(2126188,2373413)}
  items=[];body=[]
  for spec in a['prices']:
   nm=str(spec['nm_id']);g=pr[nm];target=Decimal(str(spec['target_cny']));assert g['vendorCode']==spec['article']and g.get('clubDiscount')==0
   if price(g)==target:items.append(dict(spec,status='already_done'));continue
   assert g==baseline[nm],'Price or discount changed since agreed snapshot: '+spec['article']
   discount=g['discount'];base=target/(Decimal(100-discount)/100)
   if base!=base.to_integral_value():discount=50;base=target*2
   assert base==base.to_integral_value()and base>0 and base*Decimal(100-discount)/100==target
   request=dict(nmID=spec['nm_id'],price=int(base),discount=discount);body.append(request);items.append(dict(spec,status='ready',request=request,discount_before=g['discount']))
   lock=c.get('china_agent:price_write_lock:v1:'+nm)
   assert not lock or lock.get('status')not in('submitting','submitted','uncertain'),'Existing unresolved price write'
  e.update(before=before,prices_before=pr,published_before=pub,price_items=items);save()
  arts=[i['article']for i in a['prices']]+['22-FurBigScarf-redrice'];stock=read_stock(arts,'msk');assert stock['coverage_complete']and stock['cost_currency']=='CNY'
  own=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');assert (datetime.now(timezone.utc)-datetime.fromisoformat(own['own']['observed_at'])).total_seconds()<86400
  targetmap={str(i['nm_id']):i['target_cny']for i in a['prices']};targetmap['1560345286']=float(price(pr['1560345286']))
  prs=dict(rows=[dict(nm_id=int(nm),article=pr[nm]['vendorCode'],seller_price=target)for nm,target in targetmap.items()],observed_at=stamp())
  models=model_rows(dict(products=own['own'],prices=prs,stock=stock,fx=own['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  assert not models['missing']
  for nm,target in targetmap.items():
   m=models['rows'][nm];assert m['stock_free']>0 and not m['buyout_fallback']
   chars_nm={s['sizeID']for s in pr[nm]['sizes']};assert sum(r['amount']for rows in pub.values()for r in rows if r['chrtId']in chars_nm)>0,'No published stock'
   required=0 if nm=='1535337771'else target*.05;assert m['expected_margin_before_ads_cny']>required,'Economics changed for '+nm
  removals=[]
  for cid,cp in cs.items():
   if member(cp,1535337771):
    assert int(cid)==40945478 and cp['restrictions']['can_change_nms']and len(cp['nm_settings'])>1,'Unapproved new placement of3'
    removals.append(int(cid))
  cp=cs['40964981'];n=member(cp,1560345286);assert n and cp['status']==9 and cp['bid_type']=='manual'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']['recommendations']
  current=n['bids_kopecks']['recommendations'];assert current in(18,20),'22 bid already changed';assert 20%cfg['cpcStep']==0
  minimum=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',dict(advert_id=40964981,nm_ids=[1560345286],payment_type='cpc',placement_types=['recommendation']))
  row=next(r for r in minimum['bids']if r['nm_id']==1560345286);assert next(b['value']for b in row['bids']if b['type']=='recommendation'and b['currency']=='CNY')<=20
  e.update(preflight_stock=stock,target_economics=models,bid_minimum=minimum,exclusion_campaign_ids=removals,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices(wanted)==pr,'Concurrent state change'
  if removals:
   expected=copy.deepcopy(cs)
   for cid in removals:expected[str(cid)]['nm_settings']=[n for n in expected[str(cid)]['nm_settings']if n['nm_id']!=1535337771]
   k,s,_=txn('exclude3','advert-api.wildberries.ru','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':cid,'nms':{'add':[],'delete':[1535337771]}}for cid in removals]});cs=verify(expected);done(k,s,cs)
  if body:
   for i in items:
    if i['status']=='ready':c.put('china_agent:price_write_lock:v1:'+str(i['nm_id']),dict(status='submitting',execution=ROOT+':execution',selection=i,created_at=stamp()))
   k,s,res=txn('prices','discounts-prices-api.wildberries.ru','/api/v2/upload/task','POST',{'data':body});task=res.get('id');assert type(task)is int and task>0;e['upload_id']=task;save()
   completed=False
   for attempt in range(28):
    time.sleep(12);state=api('discounts-prices-api.wildberries.ru','/api/v2/history/tasks',params={'uploadID':task});e['price_task']=state;save()
    if state.get('uploadID')!=task or state.get('status')not in(3,4,5,6):continue
    details=api('discounts-prices-api.wildberries.ru','/api/v2/history/goods/task',params={'uploadID':task,'limit':1000,'offset':0});after=prices(wanted);e['price_details']=details;e['prices_after']=after;save()
    assert details.get('uploadID')==task and state['status']in(3,5),'Price task failed'
    for i in items:
     if i['status']!='ready':continue
     g=after[str(i['nm_id'])];detail=[d for d in details.get('historyGoods',[])if d.get('nmID')==i['nm_id']];assert detail and all(not d.get('errorText')for d in detail)
     assert price(g)==Decimal(str(i['target_cny']))and g['discount']==i['request']['discount']and all(s['price']==i['request']['price']for s in g['sizes'])and g['clubDiscount']==0 and g['vendorCode']==i['article']
     i.update(status='verified',readback=g);c.put('china_agent:price_write_lock:v1:'+str(i['nm_id']),dict(status='done',execution=ROOT+':execution',upload_id=task,readback=g))
    done(k,s,after);completed=True;save();break
   assert completed,'Prices still processing; never re-upload'
  if current!=20:
   assert same(states(ids),cs);expected=copy.deepcopy(cs);member(expected['40964981'],1560345286)['bids_kopecks']['recommendations']=20
   k,s,_=txn('bid22','advert-api.wildberries.ru','/api/advert/v1/bids','PATCH',{'bids':[{'advert_id':40964981,'nm_bids':[{'nm_id':1560345286,'bid_kopecks':20,'placement':'recommendations'}]}]});cs=verify(expected);done(k,s,cs)
  after=prices(wanted);final=states(ids);assert same(final,cs)
  for nm in map(str,wanted):
   if nm in targetmap and nm!='1560345286':assert price(after[nm])==Decimal(str(targetmap[nm]))
   else:assert after[nm]==pr[nm],'Unapproved price change'
  assert not any(member(cp,1535337771)for cp in final.values())
  assert member(final['40964981'],1560345286)['bids_kopecks']['recommendations']==20
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in removals+[40964981]:
   k=ROOT+':campaign:'+str(cid);c.put(k,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=stamp(),execution_key=ROOT+':execution'));reg[str(cid)]=k
  c.put('china_agent:verified_campaign_state:v1',reg)
  snap=c.get('china_agent:prices:v1')or{};merged={str(g['nmID']):g for g in snap.get('rows',[])};merged.update(after);snap.update(rows=list(merged.values()),cabinet='token_3',observed_at=stamp(),source='owner_panamas_scarves_verified',execution_key=ROOT+':execution');c.put('china_agent:prices:v1',snap)
  c.create(ROOT+':tracking',dict(status='active',execution_key=ROOT+':execution',verified_at=stamp(),first_complete_msk_day='2026-12-05',first_completed_day_review='2026-12-06',items=items,baseline_source=SOURCE,auto_revert_authorized=False,monitor_created=False,grants_action_permission=False))
  e.update(status='verified',after=final,prices_after=after,verified_at=stamp(),content_writes=0,all_other_settings_unchanged=True,minimum_auto_promo_prices_verified=False);save()
  print(json.dumps(dict(status=e['status'],wb_writes=e['wb_writes'],price_items=len(items),upload_id=e.get('upload_id'),advertising_writes=e['advertising_writes'],stock_writes=0,telegram_calls=0)))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()

