"""Exact owner-approved Dec2 batch. Journal each write once; no prices/stocks/TG."""
import copy,json,os,time,math
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_review_apply:2026-12-02:v5'
def project(c):
 return {k:copy.deepcopy(c[k])for k in ('id','status','currency','bid_type','settings')}|dict(nm_settings=sorted(copy.deepcopy(c['nm_settings']),key=lambda x:x['nm_id']))
def member(c,nm):return next((x for x in c['nm_settings']if x['nm_id']==nm),None)
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();auth=c.get(ROOT+':approval');base=c.get(ROOT+':baseline');assert auth and base
 specs=base['specs'];fund=[s for s in specs if s['kind']=='fund'];cids=sorted({s['campaign_id']for s in specs});approved=copy.deepcopy(auth)
 def authority():
  assert c.get(ROOT+':approval')==approved and auth['execution_authorized']is True and auth['telegram_forbidden']is True and auth['status']=='approved'
  assert auth['owner_id']==5122667182 and auth['specs']==specs and datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority();validate_identity(c,WB());prev=c.get(ROOT+':execution')
 if prev:print(json.dumps(dict(status=prev['status'],no_replay=True)));return
 e=dict(status='preflight',created_at=stamp(),items=[dict(s,status='ready')for s in specs],steps={},wb_writes=0,telegram_calls=0,price_writes=0,stock_writes=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 permitted=None;last_quote=0;original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();path=u.path+('?' +u.query if u.query else'')
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v1/balance','/adv/v3/fullstats')or m=='POST'and u.path in('/api/advert/v1/bids/min','/api/advert/v2/budget')))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and u.path in('/api/v3/stocks/2126188','/api/v3/stocks/2373413'))or(u.hostname=='seller-analytics-api.wildberries.ru'and m=='POST'and u.path in('/api/analytics/v1/stocks-report/wb-warehouses','/api/analytics/v1/stocks-report/seller-warehouses'))
  write=u.hostname in('advert-api.wildberries.ru','advert-api.wildberries.cn')and permitted==(m,path,kw.get('json'))
  assert private or ms or read or write,'Endpoint outside approved scope'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(method,path,body=None,params=None,host='advert-api.wildberries.ru',write=False):
  nonlocal last_quote
  if write:assert permitted==(method,path,body);authority();e['wb_writes']+=1;save()
  for attempt in range(1 if write else 3):
   if path=='/api/advert/v1/bids/min':
    delay=13-(time.monotonic()-last_quote)
    if delay>0:time.sleep(delay)
    last_quote=time.monotonic()
   else:time.sleep(.8)
   r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache,no-store'},timeout=(10,55))
   if r.status_code==429 and not write and attempt<2:time.sleep(30);continue
   if not r.ok:
    if write:e['last_rejected_response']=dict(path=path,status=r.status_code,body=r.text[:1800]);save()
    raise ValueError(path+' HTTP '+str(r.status_code))
   return r.json()if r.content else None
 def campaigns(ids):
  out={}
  for i in range(0,len(ids),50):out.update({str(x['id']):x for x in api('GET','/api/advert/v2/adverts',params=dict(ids=','.join(map(str,ids[i:i+50]))))['adverts']})
  assert set(out)==set(map(str,ids));return out
 def budgets(ids):
  rows=api('POST','/api/advert/v2/budget',dict(advertIds=ids))['adverts'];assert {x['advertId']for x in rows}==set(ids)and all(x['currency']=='CNY'for x in rows)
  return {str(x['advertId']):x['total']for x in rows}
 def goods():
  rows=[]
  for off in range(0,5000,1000):
   part=api('GET','/api/v2/list/goods/filter',params=dict(limit=1000,offset=off),host='discounts-prices-api.wildberries.ru')['data']['listGoods'];rows+=part
   if len(part)<1000:break
  else:raise ValueError('Incomplete catalogue')
  assert all(x['currencyIsoCode4217']=='CNY'for x in rows);return {str(x['nmID']):x for x in rows}
 def quote(cid,nms,zone):
  typ='search'if zone=='search'else'recommendation';j=api('POST','/api/advert/v1/bids/min',dict(advert_id=cid,nm_ids=nms,payment_type='cpc',placement_types=[typ]));out={}
  for n in j['bids']:
   vals=[v['value']for v in n['bids']if v['type']==typ and v['currency']=='CNY'];assert len(vals)==1;out[n['nm_id']]=vals[0]
  assert set(out)==set(nms);return out
 def equal(a,b):return {k:project(v)for k,v in a.items()}=={k:project(v)for k,v in b.items()}
 def read_expected(expected):
  for delay in (0,2,4,8,12):
   if delay:time.sleep(delay)
   after=campaigns(allids)
   if equal(after,expected):return after
  raise ValueError('Exact campaign readback mismatch; never repeat mutation')
 def submit(label,method,path,body,before,host='advert-api.wildberries.ru'):
  nonlocal permitted
  authority();key=ROOT+':step:'+label;step=dict(status='submitting',request=dict(method=method,path=path,body=body),before=copy.deepcopy(before),submitted_at=stamp());assert c.create(key,step),'Never replay existing mutation'
  e['steps'][label]=key;e['status']='applying';save();permitted=(method,path,body)
  try:step.update(response=api(method,path,body,host=host,write=True),status='accepted');c.put(key,step)
  except Exception as ex:step.update(status='uncertain',reason=str(ex));c.put(key,step);raise
  finally:permitted=None
  return key,step
 def verified(key,step,after):step.update(status='verified',after=copy.deepcopy(after),verified_at=stamp());c.put(key,step)
 try:
  cat=api('GET','/adv/v1/promotion/count');allids=sorted({x['advertId']for g in cat['adverts']if g['status']in(9,11)for x in g['advert_list']}|set(cids)|{41779660})
  cs=campaigns(allids);before=copy.deepcopy(cs);e['before']=before;cfg=api('GET','/api/advert/v1/config');assert cfg['currency']=='CNY';e['config']=cfg
  prices=goods();e['prices_before']=prices;bal=budgets([s['campaign_id']for s in fund]);e['budgets_before']=bal
  raw=[]
  for off in range(0,len(cids),50):raw+=api('GET','/adv/v3/fullstats',params=dict(ids=','.join(map(str,cids[off:off+50])),beginDate='2026-11-29',endDate='2026-12-01'))
  e['fresh_statistics']=raw
  needed={n['nm_id']for cid in cids for n in cs[str(cid)]['nm_settings']}|{1473245498}
  needed|={n['nmId']for cp in raw for day in cp['days']for app in day['apps']for n in app['nms']if n.get('orders',0)>0}
  assert all(str(nm)in prices for nm in needed)
  arts=sorted({prices[str(nm)]['vendorCode']for nm in needed});previous_read=c.get('china_agent:owner_review_apply:2026-12-02:v4:execution')or{}
  ms=previous_read.get('stock_msk');gua=previous_read.get('stock_gua')
  recent=ms and gua and all((datetime.now(timezone.utc)-datetime.fromisoformat(x['observed_at'])).total_seconds()<720 for x in (ms,gua))and all({x['article'].casefold()for x in r['rows']}>={a.casefold()for a in arts}for r in (ms,gua))
  if not recent:ms=read_stock(arts,'msk');gua=read_stock(arts,'guangzhou')
  assert ms['coverage_complete']and gua['coverage_complete']and ms['cost_currency']==gua['cost_currency']=='CNY'
  e['stock_msk']=ms;e['stock_gua']=gua;stock={'msk':{x['article'].casefold():x for x in ms['rows']},'guangzhou':{x['article'].casefold():x for x in gua['rows']}}
  chars=sorted({x['sizeID']for nm in needed for x in prices[str(nm)]['sizes']});pub={}
  for wh in (2126188,2373413):
   vals={}
   for off in range(0,len(chars),1000):
    rr=api('POST','/api/v3/stocks/'+str(wh),dict(chrtIds=chars[off:off+1000]),host='marketplace-api.wildberries.ru');vals.update({x['chrtId']:x['amount']for x in rr['stocks']})
   assert set(vals)<=set(chars);pub[str(wh)]=vals
  e['published_stock']=pub
  # Official WB-warehouse quantity is sellable; transit is not.
  fbo=api('POST','/api/analytics/v1/stocks-report/wb-warehouses',dict(nmIds=sorted(needed),limit=250000,offset=0),host='seller-analytics-api.wildberries.ru');e['fbw_stock']=fbo
  frows=fbo['data']['items'];assert len(frows)<250000;fq={}
  for x in frows:fq[x['nmId']]=fq.get(x['nmId'],0)+x.get('quantity',0)
  time.sleep(21)
  seller=api('POST','/api/analytics/v1/stocks-report/seller-warehouses',dict(nmIds=sorted(needed),limit=250000,offset=0),host='seller-analytics-api.wildberries.ru');e['all_seller_stock']=seller
  sr=seller['data']['items'];assert len(sr)<250000;sf={}
  for x in sr:sf[x['nmId']]=sf.get(x['nmId'],0)+x.get('quantity',0)
  def published(nm):return max(sum(pub[str(wh)].get(x['sizeID'],0)for wh in (2126188,2373413)for x in prices[str(nm)]['sizes']),sf.get(nm,0))+fq.get(nm,0)
  def model(nm):
   old=copy.deepcopy(base['models'].get(str(nm),{}));art=prices[str(nm)]['vendorCode'];route=old.get('warehouse_role')or'msk';st=stock[route][art.casefold()];ps={x['discountedPrice']for x in prices[str(nm)]['sizes']};assert len(ps)==1;price=next(iter(ps));cost=st['price']/100 if isinstance(st.get('price'),(int,float))and st['price']>0 else old.get('own_cogs_cny')
   assert all(isinstance(old.get(k),(int,float))for k in ['buyout','logistics_cny','fx_rub_per_cny','commission_pct','tax_pct','payment_reserve_pct'])and isinstance(cost,(int,float))
   o=base['own'].get(str(nm),{});delivery=max(old['logistics_cny'],(o.get('average_delivery_cost')or 0)/old['fx_rub_per_cny']);reverse=(o.get('backwardlogisticsum')or 0)/old['sample_size']/old['fx_rub_per_cny']if old.get('sample_size')else 0
   margin=old['buyout']*(price*(1-(old['commission_pct']+old['tax_pct']+old['payment_reserve_pct'])/100)-cost)-delivery-reverse
   return dict(price=price,cost=cost,buyout=old['buyout'],sample=old.get('sample_size'),margin=margin,stock_free=st['stock']-st['reserve'],published=published(nm),planned=old.get('buyout_fallback'))
  e['models_fresh']={};e['unavailable_models']={}
  for nm in needed:
   try:e['models_fresh'][str(nm)]=model(nm)
   except (AssertionError,KeyError,TypeError,ValueError)as ex:e['unavailable_models'][str(nm)]=str(ex)or type(ex).__name__
  # Missing economics cannot block stock-only removals or reductions, but any
  # increase/addition or attributed-profit funding still requires its own model.
  availability_only={s['nm_id']for s in specs if s['kind']=='exclude'and s['campaign_id']in(40933588,41187173,41270309,41332083)}
  for i in e['items']:
   try:
    cid=str(i['campaign_id']);cp=cs[cid];assert cp['currency']=='CNY'and cp['status']in(9,11)and cp['settings']['payment_type']=='cpc'
    if i['kind']=='fund':
     assert i['amount_cny']*100>=cfg['minTopUp'];assert bal[cid]<=base['budget_reference'][cid]+2,'Possible newer deposit: not repeating';continue
    if i['kind']=='pause':
     assert {n['nm_id']for n in cp['nm_settings']}=={1473243898};
     if cp['status']==11:i['status']='already_done'
     continue
    nm=i['nm_id'];n=member(cp,nm);assert prices[str(nm)]['vendorCode']==i['article']
    if i['kind']=='exclude':
     if not n:i['status']='already_done';continue
     assert cp.get('restrictions',{}).get('can_change_nms')
     if nm in availability_only:
      assert published(nm)==0 and all(stock[z][i['article'].casefold()]['stock']-stock[z][i['article'].casefold()]['reserve']<=0 for z in stock),'Stock restored since approval'
    elif i['kind']=='bid':
     assert n and cp['settings']['placements'][i['placement']];v=n['bids_kopecks'][i['placement']];assert v in(i['old_minor'],i['target_minor']),'Bid changed since approval'
     if v==i['target_minor']:i['status']='already_done';continue
     assert i['target_minor']%cfg['cpcStep']==0
     if i['target_minor']>v:assert e['models_fresh'][str(nm)]['margin']>e['models_fresh'][str(nm)]['price']*.05 and published(nm)>0
    elif i['kind']=='add':
     assert cp['settings']['placements'][i['placement']]and len(cp['nm_settings'])<50
     if n:
      assert n['bids_kopecks'][i['placement']]==i['target_minor'];i['status']='already_done';continue
     m=e['models_fresh'][str(nm)];assert m['stock_free']>0 and m['published']>0 and m['margin']>m['price']*.05
     assert not any(member(z,nm)for z in cs.values()if z['status']==9),'Already advertised elsewhere'
     subject=next(g['subject']['id']for g in base['states'][cid]['nm_settings']if g['subject']['name'].casefold()=='сумки')
     i['subject_id']=subject;i['peer_nm_id']=next(x['nm_id']for x in cp['nm_settings']if x['subject']['id']==subject)
   except (AssertionError,KeyError,ValueError,TypeError)as ex:i.update(status='blocked',reason=str(ex)or type(ex).__name__)
  for cid in cids:
   for zone in ('search','recommendations'):
    selected=[i for i in e['items']if i['campaign_id']==cid and i['kind']=='bid'and i['status']=='ready'and i['placement']==zone]
    if not selected:continue
    try:
     prior=previous_read.get('items',[]);recent_quotes=previous_read.get('preflight_completed_at')and(datetime.now(timezone.utc)-datetime.fromisoformat(previous_read['preflight_completed_at'])).total_seconds()<600
     q={i['nm_id']:next((x.get('minimum_minor')for x in prior if x.get('kind')=='bid'and x.get('campaign_id')==cid and x.get('nm_id')==i['nm_id']and x.get('placement')==zone),None)for i in selected}if recent_quotes else{}
     if not q or any(v is None for v in q.values()):q=quote(cid,[i['nm_id']for i in selected],zone)
     for i in selected:
      i['minimum_minor']=q[i['nm_id']]
      if q[i['nm_id']]>i['target_minor']:i.update(status='blocked',reason='Exact minimum exceeds approved target')
    except Exception as ex:
     for i in selected:i.update(status='blocked',reason=str(ex))
  # All funding uses the projected actual membership and ALL positive/negative attributions.
  for i in e['items']:
   if i['kind']!='fund'or i['status']!='ready':continue
   try:
    cid=i['campaign_id'];assert not any(x['campaign_id']==cid and x['status']=='blocked'for x in e['items']),'Related action blocked'
    members={n['nm_id']for n in cs[str(cid)]['nm_settings']};members-={x['nm_id']for x in specs if x['kind']=='exclude'and x['campaign_id']==cid}
    rawcp=next(r for r in raw if r['advertId']==cid);spend=0;contribution=0;covered=0
    for day in rawcp['days']:
     for app in day['apps']:
      for r in app['nms']:
       nm=r['nmId'];paid=r.get('sum',0)>0 or r.get('clicks',0)>0
       if paid and nm not in members:continue
       spend+=r.get('sum',0)
       if r.get('orders',0):contribution+=r['orders']*e['models_fresh'][str(nm)]['margin'];covered+=r['orders']
    assert contribution>spend and covered>0,'Current all-attribution continuation economics not positive'
    i['fresh_economics']=dict(spend=spend,expected_contribution=contribution,expected_after_ads=contribution-spend,orders=covered,not_realized_profit=True)
   except Exception as ex:i.update(status='blocked',reason=str(ex)or type(ex).__name__)
  save();assert equal(campaigns(allids),cs),'Campaign changed during preflight';e['preflight_completed_at']=stamp();save()
  # A previous rejected multi-campaign request is never replayed. Reconcile
  # actual membership above, then submit separate <=10-SKU campaign scopes.
  for cid in cids:
   selected=[i for i in e['items']if i['kind']=='exclude'and i['status']=='ready'and i['campaign_id']==cid]
   for offset in range(0,len(selected),10):
    batch=selected[offset:offset+10];assert equal(campaigns(allids),cs);expected=copy.deepcopy(cs)
    for i in batch:expected[str(cid)]['nm_settings']=[x for x in expected[str(cid)]['nm_settings']if x['nm_id']!=i['nm_id']]
    assert expected[str(cid)]['nm_settings'];body=dict(nms=[dict(advert_id=cid,nms=dict(add=[],delete=[i['nm_id']for i in batch]))])
    try:key,step=submit('exclude:'+str(cid)+':'+str(offset),'PATCH','/adv/v0/auction/nms',body,cs,host='advert-api.wildberries.cn'if cid==41187173 else'advert-api.wildberries.ru')
    except ValueError:
     rejection=e.get('last_rejected_response',{})
     if rejection.get('status')not in(400,403):raise
     after=campaigns(allids);assert equal(after,cs),'Rejected request changed state; stop reconciliation'
     stepkey=e['steps']['exclude:'+str(cid)+':'+str(offset)];st=c.get(stepkey);st.update(status='rejected_verified_unchanged',verified_at=stamp(),rejection=rejection);c.put(stepkey,st)
     for i in batch:i.update(status='blocked',reason=rejection.get('body','API rejected'))
     save();continue
    cs=read_expected(expected);verified(key,step,cs)
    for i in batch:i.update(status='verified',verified_at=stamp())
    save()
  selected=[i for i in e['items']if i['kind']=='bid'and i['status']=='ready']
  if selected:
   assert equal(campaigns(allids),cs);expected=copy.deepcopy(cs)
   for i in selected:member(expected[str(i['campaign_id'])],i['nm_id'])['bids_kopecks'][i['placement']]=i['target_minor']
   body=dict(bids=[dict(advert_id=cid,nm_bids=[dict(nm_id=i['nm_id'],bid_kopecks=i['target_minor'],placement=i['placement'])for i in selected if i['campaign_id']==cid])for cid in sorted({i['campaign_id']for i in selected})]);key,step=submit('bids','PATCH','/api/advert/v1/bids',body,cs);cs=read_expected(expected);verified(key,step,cs)
   for i in selected:i.update(status='verified',verified_at=stamp())
   save()
  for i in e['items']:
   if i['kind']!='add'or i['status']!='ready':continue
   cid=str(i['campaign_id']);nm=i['nm_id'];assert quote(int(cid),[i['peer_nm_id']],i['placement'])[i['peer_nm_id']]<=i['target_minor'];assert equal(campaigns(allids),cs)
   old=copy.deepcopy(cs);key,step=submit('add','PATCH','/adv/v0/auction/nms',dict(nms=[dict(advert_id=int(cid),nms=dict(add=[nm],delete=[]))]),cs)
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    after=campaigns(allids)
    if member(after[cid],nm):break
   n=member(after[cid],nm);assert n and n['subject']['id']==i['subject_id'];check=copy.deepcopy(after);check[cid]['nm_settings']=[x for x in check[cid]['nm_settings']if x['nm_id']!=nm];assert equal(check,cs);cs=after;verified(key,step,cs)
   minimum=quote(int(cid),[nm],i['placement'])[nm]
   if minimum>i['target_minor']:
    expected=copy.deepcopy(cs);expected[cid]['nm_settings']=[x for x in expected[cid]['nm_settings']if x['nm_id']!=nm];key,step=submit('rollback-add','PATCH','/adv/v0/auction/nms',dict(nms=[dict(advert_id=int(cid),nms=dict(add=[],delete=[nm]))]),cs);cs=read_expected(expected);verified(key,step,cs);i.update(status='blocked',reason='Added item minimum too high; addition reverted');save();continue
   if n['bids_kopecks'][i['placement']]!=i['target_minor']:
    expected=copy.deepcopy(cs);member(expected[cid],nm)['bids_kopecks'][i['placement']]=i['target_minor'];key,step=submit('add-bid','PATCH','/api/advert/v1/bids',dict(bids=[dict(advert_id=int(cid),nm_bids=[dict(nm_id=nm,bid_kopecks=i['target_minor'],placement=i['placement'])])]),cs);cs=read_expected(expected);verified(key,step,cs)
   i.update(status='verified',verified_at=stamp());save()
  for i in e['items']:
   if i['kind']!='pause'or i['status']!='ready':continue
   expected=copy.deepcopy(cs);expected[str(i['campaign_id'])]['status']=11;key,step=submit('pause','GET','/adv/v0/pause?id='+str(i['campaign_id']),None,cs);cs=read_expected(expected);verified(key,step,cs);i.update(status='verified',verified_at=stamp());save()
  for i in e['items']:
   if i['kind']!='fund'or i['status']!='ready':continue
   cid=i['campaign_id'];assert equal(campaigns(allids),cs);assert not any(x['campaign_id']==cid and x['status']=='blocked'for x in e['items']),'Related action blocked'
   cb=budgets([cid])[str(cid)];assert cb<=bal[str(cid)]+2,'Concurrent deposit suspected; no replay';acct=api('GET','/adv/v1/balance');assert acct['currency']=='CNY';amount=i['amount_cny'];typ=0 if acct.get('balance',0)>=amount else 1 if acct.get('net',0)>=amount else None;assert typ is not None,'Insufficient advertising account funds'
   key,step=submit('fund:'+str(cid),'POST','/adv/v1/budget/deposit?id='+str(cid),dict(sum=amount,type=typ),dict(campaign=cs[str(cid)],budget=cb))
   for delay in(0,2,4,8,12):
    if delay:time.sleep(delay)
    ab=budgets([cid])[str(cid)]
    if ab>=cb+amount-2:break
   assert ab>=cb+amount-2,'Deposit readback mismatch; no repeat';i.update(status='verified',before_budget=cb,after_budget=ab,verified_at=stamp());verified(key,step,i);save()
  final=campaigns(allids);assert equal(final,cs);e['after']=final;e['budgets_after']=budgets([s['campaign_id']for s in fund]);e['prices_after']=goods();e['prices_unchanged']=e['prices_after']==prices;e['other_campaigns_unchanged']=all(project(before[k])==project(final[k])for k in before if int(k)not in cids)
  e.update(status='verified'if all(i['status']in('verified','already_done')for i in e['items'])else'partial',completed_at=stamp(),verified_count=sum(i['status']=='verified'for i in e['items']),already_done_count=sum(i['status']=='already_done'for i in e['items']),total_funded_cny=sum(i['amount_cny']for i in e['items']if i['kind']=='fund'and i['status']=='verified'));save()
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in cids:
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',verified_at=stamp(),before=before[str(cid)],after=final[str(cid)],execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg);print(json.dumps({k:e[k]for k in ['status','verified_count','already_done_count','total_funded_cny','wb_writes','telegram_calls']}))
 except Exception as ex:
  uncertain=any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values());e.update(status='uncertain'if uncertain else'partial'if e['wb_writes']else'blocked',reason=str(ex)[:450],completed_at=stamp());save();raise
if __name__=='__main__':main()

