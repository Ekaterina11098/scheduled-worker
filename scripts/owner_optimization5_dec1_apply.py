"""Owner Dec1 approved exact18 target5 actions. Idempotent and journaled; no prices, funding or Telegram."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_optimization5_apply:2026-12-01:v1'
PROPOSAL='china_agent:owner_optimization5:2026-12-01:v1:proposal'
SPECS=json.loads("[{\"kind\":\"reduce\",\"campaign_id\":40933588,\"nm_id\":1473243891,\"article\":\"0-NoelBag-green\",\"placement\":\"recommendations\",\"old_minor\":39,\"target_minor\":28},{\"kind\":\"exclude\",\"campaign_id\":41055480,\"nm_id\":1473243440,\"article\":\"28-FabiaBag-black\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"exclude\",\"campaign_id\":41055480,\"nm_id\":1473246050,\"article\":\"648-KleoBag-cream\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"reduce\",\"campaign_id\":41298169,\"nm_id\":1473243905,\"article\":\"668-NoelBag-burgundy\",\"placement\":\"search\",\"old_minor\":37,\"target_minor\":28},{\"kind\":\"reduce\",\"campaign_id\":41298169,\"nm_id\":1473244340,\"article\":\"447-AngelaBag-burgundy\",\"placement\":\"search\",\"old_minor\":31,\"target_minor\":28},{\"kind\":\"reduce\",\"campaign_id\":41967612,\"nm_id\":1473244342,\"article\":\"449-AngelaBag-chocolate\",\"placement\":\"search\",\"old_minor\":30,\"target_minor\":28},{\"kind\":\"reduce\",\"campaign_id\":41967612,\"nm_id\":1473244359,\"article\":\"579-AngelaBag-burgundy\",\"placement\":\"search\",\"old_minor\":32,\"target_minor\":28},{\"kind\":\"exclude\",\"campaign_id\":41967612,\"nm_id\":1473244357,\"article\":\"577-AngelaBag-brown\",\"placement\":\"search\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"reduce\",\"campaign_id\":41967612,\"nm_id\":1473245497,\"article\":\"73-BonnieBag-black\",\"placement\":\"search\",\"old_minor\":33,\"target_minor\":28},{\"kind\":\"reduce\",\"campaign_id\":42068228,\"nm_id\":1473244988,\"article\":\"024-SilviaBag-gray\",\"placement\":\"search\",\"old_minor\":38,\"target_minor\":28},{\"kind\":\"reduce\",\"campaign_id\":42068228,\"nm_id\":1473242772,\"article\":\"479-DominiqueBag-cream\",\"placement\":\"search\",\"old_minor\":33,\"target_minor\":28},{\"kind\":\"exclude\",\"campaign_id\":42088552,\"nm_id\":2129199360,\"article\":\"71-CelineaBag-zcoffee\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"exclude\",\"campaign_id\":42088552,\"nm_id\":2245828178,\"article\":\"338-CristineBag-ebony\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"exclude\",\"campaign_id\":42088552,\"nm_id\":2128836687,\"article\":\"026-MadisonBag-zcoffee\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"exclude\",\"campaign_id\":42088552,\"nm_id\":2245828292,\"article\":\"341-ElodieBag-black\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"exclude\",\"campaign_id\":42088552,\"nm_id\":2245828213,\"article\":\"360-CelesteBag-coffee\",\"placement\":\"recommendations\",\"old_minor\":28,\"target_minor\":null},{\"kind\":\"add\",\"campaign_id\":40945502,\"nm_id\":1560345288,\"article\":\"37-FurManizhka-dbrown\",\"placement\":\"recommendations\",\"old_minor\":null,\"target_minor\":18,\"subject_id\":756},{\"kind\":\"add\",\"campaign_id\":40964981,\"nm_id\":1560345287,\"article\":\"23-FurBigScarf-white\",\"placement\":\"recommendations\",\"old_minor\":null,\"target_minor\":18,\"subject_id\":57}]")
CIDS=sorted({s['campaign_id']for s in SPECS})
def project(c):
 return {k:copy.deepcopy(c[k])for k in('id','status','currency','bid_type','settings')}|dict(nm_settings=sorted(copy.deepcopy(c['nm_settings']),key=lambda n:n['nm_id']))
def member(c,nm):return next((r for r in c['nm_settings']if r['nm_id']==nm),None)
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();auth=c.get(ROOT+':approval')
 def authority():
  assert auth and c.get(ROOT+':approval')==auth and auth['scope']==SPECS and auth['status']=='approved'and auth['owner_id']==5122667182 and auth['execution_authorized']is True and auth['telegram_forbidden']is True
  assert datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
  assert c.get('china_agent:advertising_target_drr:v1')['target_drr_pct']==5
 authority();validate_identity(c,WB())
 previous=c.get(ROOT+':execution')
 if previous:print(json.dumps(dict(status=previous['status'],existing=True,wb_writes=0)));return
 e=dict(status='preflight',approval_key=ROOT+':approval',proposal_key=PROPOSAL,created_at=stamp(),items=[],steps={},wb_writes=0,price_writes=0,budget_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 permitted=None;last_quote=0
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  wbread=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats')or m=='POST'and u.path in('/api/advert/v1/bids/min','/api/advert/v2/budget')))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and u.path=='/api/v3/stocks/2126188')
  write=u.hostname=='advert-api.wildberries.ru'and m=='PATCH'and permitted==(u.path,kw.get('json'))
  assert private or ms or wbread or write,'Forbidden external endpoint'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal last_quote
  if method=='PATCH':
   assert permitted==(path,body);authority();e['wb_writes']+=1;save()
  for attempt in range(3 if method!='PATCH'else 1):
   if path=='/api/advert/v1/bids/min':
    delay=13-(time.monotonic()-last_quote)
    if delay>0:time.sleep(delay)
    last_quote=time.monotonic()
   else:time.sleep(.8)
   r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache'},timeout=(10,55))
   if r.status_code==429 and method!='PATCH'and attempt<2:
    wait=max(30,min(60,int(r.headers.get('Retry-After','30'))));time.sleep(wait);continue
   if not r.ok:raise ValueError(path+' HTTP '+str(r.status_code))
   return r.json()if r.content else None
 def campaigns(ids=CIDS):
  rows=api('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts'];assert {x['id']for x in rows}==set(ids)
  return {str(x['id']):x for x in rows}
 def goods():
  out={}
  for offset in range(0,4000,1000):
   rows=api('GET','/api/v2/list/goods/filter',params=dict(limit=1000,offset=offset),host='discounts-prices-api.wildberries.ru')['data']['listGoods']
   out.update({str(g['nmID']):g for g in rows if g['nmID']in {s['nm_id']for s in SPECS}})
   if len(rows)<1000:break
  assert set(out)=={str(s['nm_id'])for s in SPECS};return out
 def quote(cid,nms,zone):
  typ='search'if zone=='search'else'recommendation'
  raw=api('POST','/api/advert/v1/bids/min',dict(advert_id=cid,nm_ids=nms,payment_type='cpc',placement_types=[typ]))
  out={}
  for n in raw['bids']:
   values=[b['value']for b in n['bids']if b['type']==typ and b['currency']=='CNY'];assert len(values)==1;out[n['nm_id']]=values[0]
  assert set(out)==set(nms);return out
 def submit(label,path,body,before,scope):
  nonlocal permitted
  key=ROOT+':step:'+label
  step=dict(status='submitting',before=copy.deepcopy(before),items=copy.deepcopy(scope),request=dict(method='PATCH',path=path,body=body),submitted_at=stamp())
  assert c.create(key,step),'Existing write step: never replay'
  e['steps'][label]=key;e['status']='applying';save();permitted=(path,body)
  try:step.update(response=api('PATCH',path,body),status='accepted');c.put(key,step)
  except Exception as ex:step.update(status='uncertain',reason=str(ex));c.put(key,step);raise
  finally:permitted=None
  return key,step
 def equal(a,b):return {k:project(v)for k,v in a.items()}=={k:project(v)for k,v in b.items()}
 def read_expected(expected):
  for delay in (0,2,4,8,12):
   if delay:time.sleep(delay)
   after=campaigns()
   if equal(after,expected):return after
  raise ValueError('WB exact full-campaign readback mismatch; no repeated writes')
 try:
  proposal=c.get(PROPOSAL);assert len(proposal['proposals'])==18
  for s in SPECS:
   rows=[z for z in proposal['proposals']if z['campaign_id']==s['campaign_id']and z['nm_id']==s['nm_id']];assert len(rows)==1 and rows[0]['article']==s['article']
   assert rows[0]['proposed_cny']==(s['target_minor']/100 if s['target_minor']is not None else None)
  cat=api('GET','/adv/v1/promotion/count');allids=sorted({v['advertId']for a in cat['adverts']if a['status']in(9,11)for v in a['advert_list']}|set(CIDS))
  allc=campaigns(allids);cs={str(cid):allc[str(cid)]for cid in CIDS};e['before']=copy.deepcopy(cs);e['all_campaigns_before']=allc
  config=api('GET','/api/advert/v1/config');assert config['currency']=='CNY';e['config']=config
  prices=goods();e['prices_before']=prices
  e['budgets_readonly']=api('POST','/api/advert/v2/budget',{'advertIds':CIDS})
  e['fresh_statistics']=api('GET','/adv/v3/fullstats',params=dict(ids=','.join(map(str,CIDS)),beginDate='2026-11-28',endDate='2026-12-01'))
  additions=[s for s in SPECS if s['kind']=='add'];arts=[s['article']for s in additions]
  stocks=read_stock(arts,'msk');assert stocks['coverage_complete']and stocks['cost_currency']=='CNY'and stocks['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a';e['stock_preflight']=stocks;sm={z['article']:z for z in stocks['rows']}
  chars=[z['sizeID']for s in additions for z in prices[str(s['nm_id'])]['sizes']]
  published=api('POST','/api/v3/stocks/2126188',dict(chrtIds=chars),host='marketplace-api.wildberries.ru');pub={x['chrtId']:x['amount']for x in published['stocks']};assert set(pub)==set(chars);e['published_stock']=published
  basis=c.get('china_agent:owner_fur37_23_add:2026-12-01:v1:basis');assert basis
  reference=c.get('china_agent:owner_optimization5:2026-12-01:v1:collection')
  oldprices={str(g['nmID']):g for g in reference['data']['prices']['rows']}
  for s in SPECS:
   item=dict(s,status='ready');e['items'].append(item)
   try:
    cid=str(s['campaign_id']);cp=cs[cid];nm=s['nm_id'];g=prices[str(nm)];n=member(cp,nm)
    assert cp['status']in(9,11)and cp['currency']=='CNY'and cp['bid_type']=='manual'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements'][s['placement']]
    assert g['vendorCode']==s['article']and g['currencyIsoCode4217']=='CNY'
    if s['kind']=='exclude':
     if n is None:item.update(status='already_done');continue
     assert n['bids_kopecks'][s['placement']]==s['old_minor'],'Bid changed since agreed exclusion'
     assert {z['discountedPrice']for z in g['sizes']}=={z['discountedPrice']for z in oldprices[str(nm)]['sizes']},'Price changed since agreed exclusion'
     assert cp.get('restrictions',{}).get('can_change_nms')and len(cp['nm_settings'])>sum(z['kind']=='exclude'and str(z['campaign_id'])==cid for z in SPECS)
    elif s['kind']=='reduce':
     assert n,'Approved item no longer in campaign'
     current=n['bids_kopecks'][s['placement']];assert current in(s['old_minor'],s['target_minor']),'Bid differs from approved before/target'
     if current==s['target_minor']:item.update(status='already_done');continue
     assert 0<s['target_minor']<current and s['target_minor']%config['cpcStep']==0
    else:
     amount=sum(pub[z['sizeID']]for z in g['sizes']);st=sm[s['article']];b=basis[str(nm)];price_set={z['discountedPrice']for z in g['sizes']};assert len(price_set)==1;price=next(iter(price_set))
     assert amount>0 and st['stock']-st['reserve']>0 and st['price']>0,'Published/free stock unavailable'
     assert b['sample']>=20 and 0<b['buyout']<=1
     margin=b['buyout']*(price*b['net']-st['price']/100)-b['logistics']-b.get('reverse',0)
     assert margin>price*.05,'New exact price/cost cannot support5% model'
     item.update(published_stock=amount,cost_cny=st['price']/100,price_cny=price,margin_before_ads_cny=margin,profit_at5_cny=margin-price*.05,buyout=b['buyout'],sample=b['sample'])
     if n:
      assert n['bids_kopecks'][s['placement']]==s['target_minor'],'Already present with a different bid'
      item.update(status='already_done');continue
     assert not any(member(z,nm)for z in allc.values()if z['status']==9),'Already advertised elsewhere'
     assert cp.get('restrictions',{}).get('can_change_nms')and len(cp['nm_settings'])<50
     peers=[z for z in cp['nm_settings']if z['subject']['id']==s['subject_id']];assert peers
     item['peer_nm_id']=peers[0]['nm_id']
   except (AssertionError,KeyError,ValueError,TypeError)as ex:item.update(status='blocked',reason=str(ex)or type(ex).__name__)
  save()
  for cid in CIDS:
   selected=[i for i in e['items']if i['campaign_id']==cid and i['kind']=='reduce'and i['status']=='ready']
   if not selected:continue
   try:
    qs=quote(cid,[i['nm_id']for i in selected],selected[0]['placement'])
    for i in selected:
     i['exact_minimum_minor']=qs[i['nm_id']]
     if qs[i['nm_id']]>i['target_minor']:i.update(status='blocked',reason='Exact WB minimum above approved target')
   except Exception as ex:
    for i in selected:i.update(status='blocked',reason='Minimum read unavailable: '+str(ex))
   save()
  for i in e['items']:
   if i['kind']!='add'or i['status']!='ready':continue
   try:
    mi=quote(i['campaign_id'],[i['peer_nm_id']],i['placement'])[i['peer_nm_id']];i['peer_minimum_minor']=mi;assert mi<=i['target_minor'],'Category minimum above approved target'
   except Exception as ex:i.update(status='blocked',reason=str(ex))
   save()
  assert equal(campaigns(),cs),'Campaign changed during preflight'
  e['preflight_completed_at']=stamp();save()
  selected=[i for i in e['items']if i['kind']=='exclude'and i['status']=='ready']
  if selected:
   expected=copy.deepcopy(cs)
   for i in selected:expected[str(i['campaign_id'])]['nm_settings']=[n for n in expected[str(i['campaign_id'])]['nm_settings']if n['nm_id']!=i['nm_id']]
   body=dict(nms=[dict(advert_id=cid,nms=dict(add=[],delete=[i['nm_id']for i in selected if i['campaign_id']==cid]))for cid in sorted({i['campaign_id']for i in selected})])
   key,step=submit('exclude','/adv/v0/auction/nms',body,cs,selected);cs=read_expected(expected);step.update(status='verified',after=copy.deepcopy(cs),verified_at=stamp());c.put(key,step)
   for i in selected:i.update(status='verified',verified_at=stamp(),result='absent_only_from_named_campaign')
   save()
  selected=[i for i in e['items']if i['kind']=='reduce'and i['status']=='ready']
  if selected:
   assert equal(campaigns(),cs),'Campaign changed before bid patch'
   expected=copy.deepcopy(cs)
   for i in selected:member(expected[str(i['campaign_id'])],i['nm_id'])['bids_kopecks'][i['placement']]=i['target_minor']
   body=dict(bids=[dict(advert_id=cid,nm_bids=[dict(nm_id=i['nm_id'],bid_kopecks=i['target_minor'],placement=i['placement'])for i in selected if i['campaign_id']==cid])for cid in sorted({i['campaign_id']for i in selected})])
   key,step=submit('reduce','/api/advert/v1/bids',body,cs,selected);cs=read_expected(expected);step.update(status='verified',after=copy.deepcopy(cs),verified_at=stamp());c.put(key,step)
   for i in selected:i.update(status='verified',verified_at=stamp(),result='bid_exact_target',after_minor=i['target_minor'])
   save()
  for i in e['items']:
   if i['kind']!='add'or i['status']!='ready':continue
   cid=str(i['campaign_id']);nm=i['nm_id'];before=copy.deepcopy(cs);assert equal(campaigns(),cs),'Campaign changed before addition'
   body=dict(nms=[dict(advert_id=i['campaign_id'],nms=dict(add=[nm],delete=[]))])
   key,step=submit('add:'+str(nm),'/adv/v0/auction/nms',body,cs,[i])
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    after=campaigns()
    if member(after[cid],nm):break
   else:raise ValueError('Added item not in WB readback; no replay')
   old=project(before[cid]);new=project(after[cid]);newmember=member(after[cid],nm);new['nm_settings']=[n for n in new['nm_settings']if n['nm_id']!=nm]
   assert old==new and newmember['subject']['id']==i['subject_id']and newmember['bids_kopecks']['search']==0
   assert all(project(after[k])==project(before[k])for k in before if k!=cid),'Unrelated campaign changed'
   cs=after;step.update(status='verified',after=copy.deepcopy(cs),verified_at=stamp());c.put(key,step)
   minimum=quote(i['campaign_id'],[nm],i['placement'])[nm];i['exact_added_minimum_minor']=minimum;save()
   if minimum>i['target_minor']:
    expected=copy.deepcopy(cs);expected[cid]['nm_settings']=[n for n in expected[cid]['nm_settings']if n['nm_id']!=nm]
    key,step=submit('rollback-new:'+str(nm),'/adv/v0/auction/nms',dict(nms=[dict(advert_id=i['campaign_id'],nms=dict(add=[],delete=[nm]))]),cs,[i]);cs=read_expected(expected);step.update(status='verified',after=copy.deepcopy(cs),verified_at=stamp());c.put(key,step);i.update(status='blocked',reason='Added item exact minimum above18; only this new addition reverted');save();continue
   if member(cs[cid],nm)['bids_kopecks'][i['placement']]!=i['target_minor']:
    expected=copy.deepcopy(cs);member(expected[cid],nm)['bids_kopecks'][i['placement']]=i['target_minor']
    body=dict(bids=[dict(advert_id=i['campaign_id'],nm_bids=[dict(nm_id=nm,bid_kopecks=i['target_minor'],placement=i['placement'])])])
    key,step=submit('add-bid:'+str(nm),'/api/advert/v1/bids',body,cs,[i]);cs=read_expected(expected);step.update(status='verified',after=copy.deepcopy(cs),verified_at=stamp());c.put(key,step)
   i.update(status='verified',after_minor=i['target_minor'],verified_at=stamp(),result='added_exact_bid');save()
  after=campaigns();assert equal(after,cs),'Final state drift'
  for i in e['items']:
   if i['status']not in('verified','already_done'):continue
   n=member(after[str(i['campaign_id'])],i['nm_id'])
   assert (n is None)if i['kind']=='exclude'else(n and n['bids_kopecks'][i['placement']]==i['target_minor'])
  e['prices_after']=goods();e['prices_unchanged_during_execution']=e['prices_after']==prices
  after_all=campaigns(allids);e['other_campaigns_unchanged']=all(project(z)==project(after_all[k])for k,z in allc.items()if int(k)not in CIDS)
  e.update(status='verified'if all(i['status']in('verified','already_done')for i in e['items'])else'partial',after=after,verified_at=stamp(),verified_count=sum(i['status']=='verified'for i in e['items']),already_done_count=sum(i['status']=='already_done'for i in e['items']));save()
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid,cp in after.items():
   key=ROOT+':campaign:'+cid;receipt=dict(status='verified',verified_at=e['verified_at'],before=e['before'][cid],after=cp,execution_key=ROOT+':execution',items=[i for i in e['items']if str(i['campaign_id'])==cid and i['status']in('verified','already_done')]);c.put(key,receipt);reg[cid]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  assert c.get(ROOT+':execution')['status']==e['status']
  print(json.dumps({k:e[k]for k in('status','verified_count','already_done_count','wb_writes','price_writes','budget_writes','stock_writes','telegram_calls','other_campaigns_unchanged','prices_unchanged_during_execution')}))
 except Exception as ex:
  e.update(status='uncertain'if e['wb_writes']else'blocked',reason=str(ex)[:400],completed_at=stamp());save();raise
if __name__=='__main__':main()
