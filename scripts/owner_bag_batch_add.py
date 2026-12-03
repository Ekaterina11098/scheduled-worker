"""Apply an explicit private owner addition package; no funding, prices, or messaging."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock

def member(c,nm):return next((r for r in c['nm_settings']if r['nm_id']==nm),None)
def equal(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}

def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 root=os.environ['OWNER_REQUEST_ROOT'];assert root.startswith('china_agent:owner_')
 c=Cache();auth=c.get(root+':approval')
 def authority():
  assert auth and c.get(root+':approval')==auth and auth['execution_authorized']and auth['owner_id']==5122667182
  assert auth['scope']=='add_only_recommendation_cpc'and datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority()
 if c.get(root+':execution'):print('Existing execution; no replay');return
 assert c.lease(root),'Advertising executor busy; no write attempted'
 e=dict(status='preflight',created_at=stamp(),items=[],steps={},wb_writes=0,price_writes=0,budget_writes=0,stock_writes=0,moysklad_writes=0,telegram_calls=0)
 assert c.create(root+':execution',e)
 def save():c.put(root+':execution',json.loads(json.dumps(e)))
 permitted=None;lastquote=0;original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'
  read=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config')or m=='POST'and u.path in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/')))
  write=u.hostname=='advert-api.wildberries.ru'and permitted==(m,u.path,kw.get('json'))
  assert private or ms or read or write,'Endpoint outside addition scope'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(method,path,body=None,params=None,host='advert-api.wildberries.ru',write=False):
  nonlocal lastquote
  if write:authority();assert permitted==(method,path,body);e['wb_writes']+=1;save()
  for attempt in range(1 if write else 3):
   delay=max(0,13-(time.monotonic()-lastquote))if path=='/api/advert/v1/bids/min'else .8
   if delay:time.sleep(delay)
   if path=='/api/advert/v1/bids/min':lastquote=time.monotonic()
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('WB transport uncertain'if write else'WB read failed')from None
   if r.status_code==429 and not write and attempt<2:
    wait=max(30,float(r.headers.get('X-Ratelimit-Retry',30)));assert wait<=120,'Rate limit retry exceeds bounded run';time.sleep(wait);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def states(ids):
  rows=api('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts'];assert {r['id']for r in rows}==set(ids)
  return {str(r['id']):r for r in rows}
 def quote(cid,nms):
  q=api('POST','/api/advert/v1/bids/min',{'advert_id':cid,'nm_ids':nms,'payment_type':'cpc','placement_types':['recommendation']})
  out={}
  for n in q['bids']:
   vals=[b['value']for b in n['bids']if b['type']=='recommendation'and b['currency']=='CNY'];assert len(vals)==1 and type(vals[0])is int and vals[0]>0;out[n['nm_id']]=vals[0]
  assert set(out)==set(nms);return out
 def transact(label,path,body):
  nonlocal permitted
  authority();key=root+':step:'+label;step=dict(status='submitting',request=dict(method='PATCH',path=path,body=body),submitted_at=stamp())
  assert c.create(key,step),'Existing write journal; no replay';e['steps'][label]=key;save();permitted=('PATCH',path,body)
  try:step.update(response=api('PATCH',path,body,write=True),status='accepted');c.put(key,step)
  except Exception:step['status']='uncertain';c.put(key,step);raise
  finally:permitted=None
  return key,step
 def done(key,step,after):step.update(status='verified',after=after,verified_at=stamp());c.put(key,step)
 def verify(expected):
  for delay in(0,2,4,8):
   if delay:time.sleep(delay)
   got=states(ids)
   if equal(got,expected):return got
  raise ValueError('Readback mismatch; no repeated write')
 try:
  validate_identity(c,WB());specs=auth['items'];assert 0<len(specs)<=40 and len({s['nm_id']for s in specs})==len(specs)
  cfg=api('GET','/api/advert/v1/config');assert cfg['currency']=='CNY'
  inv=api('GET','/adv/v1/promotion/count');ids=sorted({v['advertId']for a in inv['adverts']if a['status']in(9,11)for v in a['advert_list']}|set(auth['candidate_campaign_ids']));assert len(ids)<=50
  cs=states(ids);before=copy.deepcopy(cs);wanted={s['nm_id']for s in specs};pr={}
  for off in range(0,10000,1000):
   rows=api('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];pr.update({str(g['nmID']):g for g in rows if g['nmID']in wanted})
   if len(rows)<1000:break
  assert set(pr)==set(map(str,wanted)),'Goods coverage incomplete'
  whs=api('GET','/api/v3/warehouses',host='marketplace-api.wildberries.ru');chars=sorted({z['sizeID']for g in pr.values()for z in g['sizes']});pub={}
  for w in whs:pub[str(w['id'])]=api('POST','/api/v3/stocks/'+str(w['id']),{'chrtIds':chars},host='marketplace-api.wildberries.ru')['stocks']
  stocks={}
  for role in sorted({s['role']for s in specs}):
   st=read_stock([s['article']for s in specs if s['role']==role],role);assert st['cost_currency']=='CNY'and st['coverage_complete'];stocks[role]=st
  cash=api('POST','/api/advert/v2/budget',{'advertIds':auth['candidate_campaign_ids']})['adverts'];balances={r['advertId']:r['total']for r in cash if r['currency']=='CNY'}
  e.update(before=before,goods=pr,warehouses=whs,published=pub,moysklad=stocks,budgets_readonly=cash);save()
  planned={k:len(v['nm_settings'])for k,v in cs.items()}
  for s in specs:
   i=dict(s,status='ready');e['items'].append(i)
   try:
    g=pr[str(s['nm_id'])];assert g['vendorCode'].casefold()==s['article'].casefold()and g['currencyIsoCode4217']=='CNY'
    price={z['discountedPrice']for z in g['sizes']};assert len(price)==1 and min(price)>0;i['price_cny']=next(iter(price))
    st=next(z for z in stocks[s['role']]['rows']if z['article'].casefold()==s['article'].casefold());assert st['price']>0 and st['stock']-st['reserve']>0,'No free source stock'
    route_wh=set(map(str,auth['warehouse_ids'][s['role']]));sizes={z['sizeID']for z in g['sizes']};i['published_route_stock']=sum(z['amount']for k,rows in pub.items()if k in route_wh for z in rows if z['chrtId']in sizes);assert i['published_route_stock']>0,'No positive published route stock'
    active=[v for v in cs.values()if v['status']==9 and member(v,s['nm_id'])]
    if active:
     i.update(status='already_active',active_campaign_ids=[v['id']for v in active]);continue
    target=next((cid for cid in s['campaign_preferences']if cs[str(cid)]['status']==9 and cs[str(cid)]['currency']=='CNY'and cs[str(cid)]['bid_type']=='manual'and cs[str(cid)]['settings']['payment_type']=='cpc'and cs[str(cid)]['settings']['placements']==dict(search=False,recommendations=True)and cs[str(cid)].get('restrictions',{}).get('can_change_nms')and {n['subject']['id']for n in cs[str(cid)]['nm_settings']}=={s['subject_id']}and planned[str(cid)]<50 and balances.get(cid,0)>0),None)
    assert target,'No funded active appropriate campaign with capacity';i['campaign_id']=target;planned[str(target)]+=1
    assert s['target_minor']>0 and s['target_minor']%cfg['cpcStep']==0 and s['target_minor']<=cfg['cpcMaxBid']
   except(AssertionError,KeyError,ValueError,TypeError,StopIteration)as ex:i.update(status='blocked',reason=str(ex)or type(ex).__name__)
  for cid in sorted({i['campaign_id']for i in e['items']if i['status']=='ready'}):
   peer=cs[str(cid)]['nm_settings'][0]['nm_id'];minimum=quote(cid,[peer])[peer]
   for i in e['items']:
    if i['status']=='ready'and i['campaign_id']==cid:
     i['peer_minimum_minor']=minimum
     if minimum>i['target_minor']:i.update(status='blocked',reason='Category minimum exceeds approved bid')
  e['preflight_completed_at']=stamp();save();assert equal(states(ids),cs),'Concurrent advertising change before execution'
  for cid in sorted({i['campaign_id']for i in e['items']if i['status']=='ready'}):
   selected=[i for i in e['items']if i['status']=='ready'and i['campaign_id']==cid];nms=[i['nm_id']for i in selected];baseline=copy.deepcopy(cs);assert equal(states(ids),cs),'Concurrent advertising change'
   key,step=transact('add:'+str(cid),'/adv/v0/auction/nms',{'nms':[{'advert_id':cid,'nms':{'add':nms,'delete':[]}}]})
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    after=states(ids)
    if all(member(after[str(cid)],nm)for nm in nms):break
   else:raise ValueError('Addition not verified; no repeated write')
   stripped=copy.deepcopy(after);stripped[str(cid)]['nm_settings']=[n for n in stripped[str(cid)]['nm_settings']if n['nm_id']not in nms];assert equal(stripped,baseline),'Unrelated changes during addition'
   cs=after;done(key,step,cs)
   # Exact new-member minima before bid changes; unknown state is never blindly retried.
   exact=quote(cid,nms);bad=[i for i in selected if exact[i['nm_id']]>i['target_minor']]
   if bad:
    removed={i['nm_id']for i in bad};expected=copy.deepcopy(cs);expected[str(cid)]['nm_settings']=[n for n in expected[str(cid)]['nm_settings']if n['nm_id']not in removed]
    k,s=transact('undo-minimum:'+str(cid),'/adv/v0/auction/nms',{'nms':[{'advert_id':cid,'nms':{'add':[],'delete':sorted(removed)}}]});cs=verify(expected);done(k,s,cs)
    for i in bad:i.update(status='blocked',reason='Exact minimum exceeds approved bid; new addition reversed',exact_minimum_minor=exact[i['nm_id']])
   selected=[i for i in selected if i not in bad];changes=[i for i in selected if member(cs[str(cid)],i['nm_id'])['bids_kopecks']['recommendations']!=i['target_minor']]
   if changes:
    expected=copy.deepcopy(cs)
    for i in changes:member(expected[str(cid)],i['nm_id'])['bids_kopecks']['recommendations']=i['target_minor']
    k,s=transact('new-bids:'+str(cid),'/api/advert/v1/bids',{'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':i['nm_id'],'bid_kopecks':i['target_minor'],'placement':'recommendations'}for i in changes]}]});cs=verify(expected);done(k,s,cs)
   for i in selected:
    n=member(cs[str(cid)],i['nm_id']);assert n['subject']['id']==i['subject_id']and n['bids_kopecks']['search']==0 and n['bids_kopecks']['recommendations']==i['target_minor'];i.update(status='verified',exact_minimum_minor=exact[i['nm_id']],verified_at=stamp())
   save()
  final=states(ids);assert equal(final,cs);e.update(after=final,verified_at=stamp(),status='verified'if all(i['status']in('verified','already_active')for i in e['items'])else'partial');save()
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in {i['campaign_id']for i in e['items']if i['status']=='verified'}:
   key=root+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=e['verified_at'],execution_key=root+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  print(json.dumps(dict(status=e['status'],verified=sum(i['status']=='verified'for i in e['items']),already_active=sum(i['status']=='already_active'for i in e['items']),blocked=sum(i['status']=='blocked'for i in e['items']),wb_writes=e['wb_writes'],other_writes=0)))
 except Exception as ex:e.update(status='uncertain'if e['wb_writes']else'blocked',reason=str(ex)[:240],completed_at=stamp());save();raise
 finally:c.release(root)

if __name__=='__main__':main()