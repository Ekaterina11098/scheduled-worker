"""Exact three owner-authorized bid increases only, no TG, prices, funding or stock writes."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_raise575579517:2026-12-06:v1'
SPECS=[(42497529,1473244355,'575-AngelaBag-black','search'),(41967612,1473244359,'579-AngelaBag-burgundy','search'),(40933588,1473243819,'517-NoelBag-white','recommendations')]
def member(c,nm):return next((n for n in c['nm_settings']if n['nm_id']==nm),None)
def same(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 def authority():
  assert a and a['owner_id']==5122667182 and a['execution_authorized']is True and a['telegram_forbidden']is True and a['target_minor']==30 and a['specs']==[list(s)for s in SPECS]
  assert c.get(ROOT+':approval')==a and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 if c.get(ROOT+':execution'):print('Existing execution: no blind replay');return
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,price_writes=0,funding_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;leased=False;last_quote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and p in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/adv/v3/fullstats')or m=='POST'and p in('/api/advert/v2/budget','/api/advert/v1/bids/min'))
  read=read or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2126188'
  write=permit is not None and permit==(u.hostname,m,p,kw.get('json'),kw.get('params'))
  assert private or ms or read or write,'Transport outside three bids'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  nonlocal last_quote
  if path=='/api/advert/v1/bids/min':
   time.sleep(max(0,13-(time.monotonic()-last_quote)));last_quote=time.monotonic()
  else:time.sleep(1)
  for attempt in range(1 if permit else 3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if permit or attempt==2:raise ValueError('WB unavailable; do not replay writes')from None
    time.sleep(3);continue
   if r.status_code==429 and not permit and attempt<2:
    time.sleep(min(max(int(r.headers.get('X-Ratelimit-Retry',30)),15),60));continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def ad(path,method='GET',body=None,params=None):return api('advert-api.wildberries.ru',path,method,body,params)
 def save():c.put(ROOT+':execution',e)
 def states(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in ad('/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def prices():
  rows=[]
  for off in range(0,5000,1000):
   j=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off});assert not j.get('error');p=j['data']['listGoods'];rows+=p
   if len(p)<1000:break
  else:raise ValueError('Incomplete catalogue')
  assert all(r['currencyIsoCode4217']=='CNY'for r in rows);return {str(r['nmID']):r for r in rows}
 def budgets():
  rows=ad('/api/advert/v2/budget','POST',{'advertIds':[s[0]for s in SPECS]})['adverts'];assert len(rows)==3 and all(r['currency']=='CNY'for r in rows);return rows
 try:
  validate_identity(c,WB())
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other advertising transaction busy'
  inv=ad('/adv/v1/promotion/count')
  ids=sorted({x['advertId']for g in inv['adverts']if g['status']in(9,11)for x in g['advert_list']}|{s[0]for s in SPECS})
  cs=states(ids);before=copy.deepcopy(cs);pr=prices();budget_before=budgets();pending=[];quotes={}
  for cid,nm,art,zone in SPECS:
   cp=cs[str(cid)];assert cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'
   assert cp['settings']['placements']==dict(search=zone=='search',recommendations=zone=='recommendations')
   n=member(cp,nm);assert n and n['bids_kopecks'][zone]in(28,30),'Unexpected current bid: no overwrite'
   assert pr[str(nm)]['vendorCode']==art
   if n['bids_kopecks'][zone]==30:continue
   typ='recommendation'if zone=='recommendations'else'search'
   q=ad('/api/advert/v1/bids/min','POST',{'advert_id':cid,'nm_ids':[nm],'payment_type':'cpc','placement_types':[typ]})
   values=[b['value']for row in q['bids']if row['nm_id']==nm for b in row['bids']if b['type']==typ and b['currency']=='CNY']
   assert len(values)==1 and 0<values[0]<=30,'Minimum too high'
   quotes[str(cid)]=q;pending.append((cid,nm,art,zone))
  needed=[s[2]for s in SPECS];native=read_stock(needed,'msk');assert native['coverage_complete']and native['cost_currency']=='CNY'
  native_map={r['article']:r for r in native['rows']}
  chars=sorted({s['sizeID']for _,nm,_,_ in SPECS for s in pr[str(nm)]['sizes']})
  pub=api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':chars})
  amounts={r['chrtId']:r['amount']for r in pub['stocks']}
  source=c.get('china_agent:advertising_source:2026-12-06:v2');assert source
  models={}
  for cid,nm,art,zone in SPECS:
   old=source['full_growth_inputs']['economics']['rows'][str(nm)];ps={s['discountedPrice']for s in pr[str(nm)]['sizes']};assert len(ps)==1;price=next(iter(ps))
   assert price==old['seller_price_cny'],'Seller price changed: do not use old conversion economics'
   st=native_map[art];assert st['price']>0 and st['stock']-st['reserve']>0
   published=sum(amounts.get(s['sizeID'],0)for s in pr[str(nm)]['sizes']);assert published>0
   q=old['buyout'];cost=st['price']/100
   margin=q*(price*(1-(old['commission_pct']+old['tax_pct']+old['payment_reserve_pct'])/100)-cost)-old['logistics_cny']-.05*price
   assert old['sample_size']>0 and q>0 and margin>0,'Current economics failed'
   models[str(nm)]=dict(article=art,price=price,cogs=cost,buyout=q,buyout_sample=old['sample_size'],published=published,stock_free=st['stock']-st['reserve'],profit_after_5pct_ads=margin,logistics_source=old.get('logistics_source'),preliminary=True)
  stats=ad('/adv/v3/fullstats',params={'ids':','.join(str(s[0])for s in SPECS),'beginDate':'2026-12-03','endDate':'2026-12-06'})
  e.update(before=before,prices_before=pr,budgets_before=budget_before,minima=quotes,models=models,native_stock=native,published_stock=pub,statistics=stats,pending=[list(s)for s in pending],already_done=[list(s)for s in SPECS if s not in pending],preflight_completed_at=stamp());save()
  assert same(states(ids),cs)and prices()==pr,'Concurrent state/price change'
  expected=copy.deepcopy(cs)
  for cid,nm,art,zone in pending:member(expected[str(cid)],nm)['bids_kopecks'][zone]=30
  if pending:
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':30,'placement':zone}for c2,nm,art,zone in pending if c2==cid]}for cid in sorted({s[0]for s in pending})]}
   authority();key=ROOT+':step:bids';j=dict(status='submitting',request=body,submitted_at=stamp());assert c.create(key,j)
   e['steps']['bids']=key;e.update(status='submitting',wb_writes=1);save();permit=('advert-api.wildberries.ru','PATCH','/api/advert/v1/bids',body,None)
   try:
    result=ad('/api/advert/v1/bids','PATCH',body);j.update(status='accepted',response=result);c.put(key,j)
   except Exception as ex:
    j.update(status='uncertain',reason=type(ex).__name__);c.put(key,j);raise
   finally:permit=None
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   after=states(ids)
   if same(after,expected):break
  assert same(after,expected),'WB readback mismatch: never repeat PATCH'
  pa=prices();assert pa==pr
  if pending:
   j.update(status='verified',after={str(s[0]):after[str(s[0])]for s in SPECS},verified_at=stamp());c.put(key,j)
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid,nm,art,zone in SPECS:
   k=ROOT+':campaign:'+str(cid);c.put(k,dict(status='verified',before=before[str(cid)],after=after[str(cid)],execution_key=ROOT+':execution',verified_at=stamp()));reg[str(cid)]=k
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified',after={str(s[0]):after[str(s[0])]for s in SPECS},prices_unchanged=True,other_campaigns_and_bids_unchanged=True,budgets_after=budgets(),verified_count=len(pending),already_done_count=3-len(pending),verified_at=stamp());save()
  print(json.dumps({k:e[k]for k in('status','verified_count','already_done_count','wb_writes','funding_writes','price_writes','telegram_calls')}))
 except Exception as ex:
  unresolved=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())
  e.update(status='needs_readback'if unresolved else'blocked',reason=type(ex).__name__+': '+str(ex)[:240],completed_at=stamp());save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
if __name__=='__main__':main()
