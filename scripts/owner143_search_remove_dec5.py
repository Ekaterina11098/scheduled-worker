"""One exact owner-approved clearance package. No stock, funding or Telegram calls."""
import copy,json,os,time
from datetime import datetime,timezone
from decimal import Decimal
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner143_search_remove:2026-12-05:v1'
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
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/api/advert/v4/fullstats')or m=='POST'and p=='/api/advert/v1/bids/min')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p in('/api/v2/list/goods/filter','/api/v2/history/tasks','/api/v2/history/goods/task')or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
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
  CID=41298169;KEEP=40933588;NM=1473245494;ART='143-ReginaBag-black'
  assert a['campaign_id']==CID and a['nm_id']==NM and a['preserve_recommendations_campaign']==KEEP and a['telegram_send'] is False
  listing=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({x['advertId']for g in listing['adverts']if g['status']in(4,9,11)for x in g['advert_list']}|{CID,KEEP})
  cs=states(ids);before=copy.deepcopy(cs);cp=cs[str(CID)]
  assert cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=True,recommendations=False)
  kept=member(cs[str(KEEP)],NM);assert kept and cs[str(KEEP)]['status']==9 and kept['bids_kopecks']['recommendations']==28
  wanted={n['nm_id']for n in cp['nm_settings']}|{NM};pr=prices(wanted);g=pr[str(NM)];assert g['vendorCode']==ART and price(g)==Decimal('495.55'),'Price changed since approved review'
  chars=[s['sizeID']for s in g['sizes']];pub={}
  for wh in(2126188,2373413):pub[str(wh)]=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars})
  stats=api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':str(CID),'beginDate':'2026-12-02','endDate':'2026-12-04'})
  rows=[r for r in stats['rows']if r['nmId']==NM];assert sum(r['orders']for r in rows)==0,'New late orders; review changed'
  assert cp['restrictions']['can_change_nms']and len(cp['nm_settings'])>1
  e.update(before=before,prices_before=pr,published=pub,typed_completed_stats=stats,preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices(wanted)==pr,'Concurrent state change'
  if member(cp,NM):
   expected=copy.deepcopy(cs);expected[str(CID)]['nm_settings']=[n for n in cp['nm_settings']if n['nm_id']!=NM]
   k,s,_=txn('exclude143','advert-api.wildberries.ru','/adv/v0/auction/nms','PATCH',{'nms':[{'advert_id':CID,'nms':{'add':[],'delete':[NM]}}]});cs=verify(expected);done(k,s,cs[str(CID)])
  else:e['already_excluded']=True
  final=states(ids);pa=prices(wanted);assert same(final,cs)and pa==pr and not member(final[str(CID)],NM)and member(final[str(KEEP)],NM)==kept
  receipt=ROOT+':campaign:'+str(CID);c.put(receipt,dict(status='verified',before=before[str(CID)],after=final[str(CID)],verified_at=stamp(),execution_key=ROOT+':execution'))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=receipt;c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after=final[str(CID)],retained_campaign=final[str(KEEP)],prices_after=pa,other_campaigns_and_prices_unchanged=True,verified_at=stamp());save()
  print(json.dumps(dict(status=e['status'],wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'partial'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()

