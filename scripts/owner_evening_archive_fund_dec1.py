"""Owner exact archive41779660 and three deposits totaling500CNY. No bids/prices/stocks/TG."""
import os,json,time,copy
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_budget_ready_model import assess_campaign
ROOT='china_agent:owner_evening_archive_fund:2026-12-01:v1'
ARCHIVE=41779660
FUND={40945502:100,40945478:100,41325622:300}
PROPOSAL='china_agent:owner_evening_review:2026-12-01:v1:proposal'
def norm(c,with_status=True):
 keys=['id','currency','bid_type','settings']+(['status']if with_status else[])
 return {k:copy.deepcopy(c[k])for k in keys}|dict(nm_settings=sorted(copy.deepcopy(c['nm_settings']),key=lambda n:n['nm_id']))
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();auth=c.get(ROOT+':approval')
 def authority():
  assert c.get(ROOT+':approval')==auth and auth['status']=='approved'and auth['owner_id']==5122667182 and auth['execution_authorized']is True and auth['telegram_forbidden']is True
  assert auth['archive_campaign_id']==ARCHIVE and {x['campaign_id']:x['amount_cny']for x in auth['funding']}==FUND and auth['total_cny']==500
  assert datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority();validate_identity(c,WB())
 previous=c.get(ROOT+':execution')
 if previous and previous['status']=='verified':print(json.dumps(dict(status=previous['status'],existing=True,no_replay=True)));return
 if previous:
  assert previous['status']=='blocked'and previous['wb_writes']==0 and not previous['steps'],'Prior write or ambiguity: no replay'
  audit=c.get(ROOT+':preflight:first-blocked');assert audit and audit['wb_writes']==0 and not audit['steps']
 e=dict(status='preflight',approval_key=ROOT+':approval',created_at=stamp(),steps={},funding=[],wb_writes=0,price_writes=0,bid_writes=0,stock_writes=0,telegram_calls=0)
 if previous:e['prior_preflight_key']=ROOT+':preflight:first-blocked';c.put(ROOT+':execution',e)
 else:assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 allowed=None;original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();path=u.path+('?' +u.query if u.query else'')
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  wbread=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v1/balance','/adv/v3/fullstats')or m=='POST'and u.path=='/api/advert/v2/budget'))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and u.path=='/api/v3/stocks/2126188')
  mutation=u.hostname=='advert-api.wildberries.ru'and allowed==(m,path,kw.get('json'))
  assert private or ms or wbread or mutation,'Outside exact authorized scope'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None,params=None,host='advert-api.wildberries.ru'):
  writing=path.startswith(('/adv/v0/pause?','/adv/v0/stop?','/adv/v1/budget/deposit?'))
  if writing:assert allowed==(method,path,body);authority();e['wb_writes']+=1;save()
  for attempt in range(1 if writing else 3):
   time.sleep(1)
   rr=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache,no-store'},timeout=(10,55))
   if rr.status_code==429 and not writing and attempt<2:time.sleep(20);continue
   if not rr.ok:raise ValueError(path+' HTTP '+str(rr.status_code))
   return rr.json()if rr.content else None
 def campaigns(ids):
  out={}
  for k in range(0,len(ids),50):
   rows=api('/api/advert/v2/adverts',params=dict(ids=','.join(map(str,ids[k:k+50]))))['adverts'];out.update({str(x['id']):x for x in rows})
  assert set(out)=={str(x)for x in ids};return out
 def budgets(ids):
  out=api('/api/advert/v2/budget','POST',dict(advertIds=ids))['adverts'];assert {x['advertId']for x in out}==set(ids)and all(x['currency']=='CNY'for x in out);return {str(x['advertId']):x['total']for x in out}
 def goods(ids):
  out={}
  for off in range(0,4000,1000):
   rows=api('/api/v2/list/goods/filter',params=dict(limit=1000,offset=off),host='discounts-prices-api.wildberries.ru')['data']['listGoods'];out.update({str(x['nmID']):x for x in rows if x['nmID']in ids})
   if len(rows)<1000:break
  assert set(out)=={str(x)for x in ids};return out
 def submit(label,path,method,body,before):
  nonlocal allowed
  key=ROOT+':step:'+label;step=dict(status='submitting',request=dict(method=method,path=path,body=body),before=copy.deepcopy(before),submitted_at=stamp());assert c.create(key,step),'Never replay an existing write'
  e['steps'][label]=key;e['status']='applying';save();allowed=(method,path,body)
  try:step.update(response=api(path,method,body),status='accepted');c.put(key,step)
  except Exception as ex:step.update(status='uncertain',reason=str(ex));c.put(key,step);raise
  finally:allowed=None
  return key,step
 def coverage(allc,target):
  out=[]
  for n in target['nm_settings']:
   alternatives=[int(cid)for cid,cp in allc.items()if int(cid)!=ARCHIVE and cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=False,recommendations=True)and any(z['nm_id']==n['nm_id']for z in cp['nm_settings'])]
   assert alternatives,'No other active placement for '+str(n['nm_id'])
   out.append(dict(nm_id=n['nm_id'],active_other_campaigns=alternatives))
  assert len(out)==11;return out
 try:
  proposal=c.get(PROPOSAL);assert proposal and proposal['target_drr_pct']==5
  catalog=api('/adv/v1/promotion/count');allids=sorted({v['advertId']for g in catalog['adverts']if g['status']in(9,11)for v in g['advert_list']}|{ARCHIVE}|set(FUND))
  allc=campaigns(allids);before=copy.deepcopy(allc);e['all_campaigns_before']=before;target=allc[str(ARCHIVE)]
  assert target['currency']=='CNY'and target['status']in(7,9,11)
  e['coverage_before']=coverage(allc,target)
  for cid in FUND:assert allc[str(cid)]['status']==9 and allc[str(cid)]['currency']=='CNY'
  e['before']=copy.deepcopy({str(cid):allc[str(cid)]for cid in [ARCHIVE]+list(FUND)})
  cfg=api('/api/advert/v1/config');assert cfg['currency']=='CNY'and all(amount*100>=cfg['minTopUp']for amount in FUND.values());e['config']=cfg
  cash=api('/adv/v1/balance');assert cash['currency']=='CNY'and max(cash.get('balance',0),cash.get('net',0))>=500,'Insufficient available advertising account funds';e['account_before']=cash
  bal=budgets(list(FUND));e['budgets_before']=bal
  for cid,amount in FUND.items():
   row=next(z for z in proposal['rows']if z['campaign_id']==cid)
   assert bal[str(cid)]<=row['balance_cny']+2,'Possible funding since proposal; do not repeat'
  nmids={n['nm_id']for cid in FUND for n in allc[str(cid)]['nm_settings']}|{1535337771,1535337778} # Read associated products too; their current prices affect downside reserve.
  prices=goods(nmids);e['prices_before']=prices
  assert all(x['currencyIsoCode4217']=='CNY'for x in prices.values())
  stock=read_stock([x['vendorCode']for x in prices.values()],'msk');assert stock['coverage_complete']and stock['cost_currency']=='CNY'and stock['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a';e['stock_preflight']=stock
  sm={x['article']:x for x in stock['rows']};chars=[z['sizeID']for x in prices.values()for z in x['sizes']]
  pubraw=api('/api/v3/stocks/2126188','POST',dict(chrtIds=chars),host='marketplace-api.wildberries.ru');pub={x['chrtId']:x['amount']for x in pubraw['stocks']};assert set(pub)==set(chars);e['published_stock']=pubraw
  raw=api('/adv/v3/fullstats',params=dict(ids=','.join(map(str,FUND)),beginDate='2026-11-28',endDate='2026-12-01'));e['statistics_before']=raw
  source=c.get('china_agent:advertising_source:2026-12-01:v2');models=copy.deepcopy(source['economics']['rows']);e['economics_checks']={}
  for nm,g in prices.items():
   st=sm[g['vendorCode']];model=models.get(nm,{})
   price_set={x['discountedPrice']for x in g['sizes']};assert len(price_set)==1;price=next(iter(price_set))
   model.update(seller_price_cny=price,stock_free=st['stock']-st['reserve'],published_stock=sum(pub[x['sizeID']]for x in g['sizes']),price_observed_at=stamp(),stock_observed_at=stock['observed_at'],published_stock_observed_at=stamp())
   if st['price']>0 and all(k in model for k in('buyout','commission_pct','tax_pct','payment_reserve_pct','logistics_cny','fx_rub_per_cny')):
    model.update(own_cogs_cny=st['price']/100,own_cogs_rub=st['price']/100*model['fx_rub_per_cny']);model['expected_margin_before_ads_cny']=model['buyout']*(price*(1-(model['commission_pct']+model['tax_pct']+model['payment_reserve_pct'])/100)-st['price']/100)-model['logistics_cny']
   models[nm]=model
  basis=c.get('china_agent:owner_fur37_23_add:2026-12-01:v1:basis')['1560345288'];g=prices['1560345288'];st=sm[g['vendorCode']];price=g['sizes'][0]['discountedPrice'];qty=sum(pub[x['sizeID']]for x in g['sizes'])
  margin=basis['buyout']*(price*basis['net']-st['price']/100)-basis['logistics']-basis.get('reverse',0)
  assert qty>0 and st['stock']-st['reserve']>0 and st['price']>0 and basis['sample']>=20 and margin>price*.05,'New37 trial cannot support continuation'
  e['economics_checks']['40945502']=dict(status='approved_bounded_new37_continuation',published_stock37=qty,price_cny=price,cost_cny=st['price']/100,profit_at5_cny=margin-price*.05,buyout=basis['buyout'],sample=basis['sample'],not_closed_profit=True)
  for cid in (40945478,41325622):
   cp=copy.deepcopy(allc[str(cid)]);cpraw=copy.deepcopy(next(x for x in raw if x['advertId']==cid));members={x['nm_id']for x in cp['nm_settings']}
   for day in cpraw['days']:
    for app in day['apps']:
     app['nms']=[x for x in app['nms']if x['nmId']in members or x.get('sum',0)==0 and x.get('clicks',0)==0]
     for k in('sum','sum_price','orders','clicks','views'):app[k]=sum(x.get(k,0)for x in app['nms'])
    for k in('sum','sum_price','orders','clicks','views'):day[k]=sum(x.get(k,0)for x in day['apps'])
   ev=assess_campaign(cp,cpraw,dict(rows=models),{},[dict(cid=None,nm=n['nm_id'],kind='price',at=stamp(),source='same-day price observation differs from dated morning model')for n in cp['nm_settings']if prices[str(n['nm_id'])]['sizes'][0]['discountedPrice']!=(source['economics']['rows'].get(str(n['nm_id']),{}).get('seller_price_cny'))],['2026-11-28','2026-11-29','2026-11-30'],stamp())
   assert ev['status']=='positive'and ev['ready'],ev.get('reason','Funding model unavailable');e['economics_checks'][str(cid)]=ev
  e['preflight_completed_at']=stamp();save()
  fresh=campaigns(allids);assert all(norm(fresh[k])==norm(v)for k,v in allc.items()),'Campaign state changed during preflight'
  e['coverage_before']=coverage(fresh,target);save()
  if target['status']==9:
   key,step=submit('pause','/adv/v0/pause?id='+str(ARCHIVE),'GET',None,target)
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    paused=campaigns([ARCHIVE])[str(ARCHIVE)]
    if paused['status']==11:break
   assert paused['status']==11 and norm(paused,False)==norm(target,False),'Pause readback mismatch'
   step.update(status='verified',after=paused,verified_at=stamp());c.put(key,step);target=paused
  e['paused_verified']=target['status']in(11,7);save()
  if target['status']==11:
   cov=campaigns(allids);e['coverage_before_archive']=coverage(cov,target);save()
   key,step=submit('archive','/adv/v0/stop?id='+str(ARCHIVE),'GET',None,target)
   for delay in(0,2,4,8,12):
    if delay:time.sleep(delay)
    archived=campaigns([ARCHIVE])[str(ARCHIVE)]
    if archived['status']==7:break
   assert archived['status']==7 and norm(archived,False)==norm(target,False),'Archive readback mismatch'
   step.update(status='verified',after=archived,verified_at=stamp());c.put(key,step);target=archived
  assert target['status']==7;e['archived_after']=target;e['archive_verified_at']=stamp();save()
  for cid,amount in FUND.items():
   current=campaigns([cid])[str(cid)];assert norm(current)==norm(before[str(cid)]),'Funding campaign settings changed'
   current_budget=budgets([cid])[str(cid)];assert current_budget<=bal[str(cid)]+2,'Concurrent deposit suspected; do not repeat'
   acct=api('/adv/v1/balance');assert acct['currency']=='CNY';typ=0 if acct.get('balance',0)>=amount else 1 if acct.get('net',0)>=amount else None;assert typ is not None,'Insufficient available funds'
   item=dict(campaign_id=cid,amount_cny=amount,status='submitting',before_budget=current_budget,before=current);e['funding'].append(item);save()
   path='/adv/v1/budget/deposit?id='+str(cid);body=dict(sum=amount,type=typ);key,step=submit('fund:'+str(cid),path,'POST',body,dict(campaign=current,budget=current_budget,account=acct))
   for delay in(0,2,4,8,12):
    if delay:time.sleep(delay)
    after_budget=budgets([cid])[str(cid)];after_campaign=campaigns([cid])[str(cid)]
    if after_budget>=current_budget+amount-2:break
   assert after_budget>=current_budget+amount-2 and norm(after_campaign)==norm(current),'Deposit readback mismatch; no repeated funding'
   item.update(status='verified',after_budget=after_budget,after=after_campaign,verified_at=stamp());step.update(status='verified',after=item,verified_at=stamp());c.put(key,step);save()
  final=campaigns(allids);assert final[str(ARCHIVE)]['status']==7 and all(norm(v)==norm(final[k])for k,v in before.items()if int(k)!=ARCHIVE),'Unrelated campaign changed'
  e['coverage_after']=coverage(final,final[str(ARCHIVE)]);e['prices_after']=goods(nmids);e['prices_unchanged']=e['prices_after']==prices;e['other_campaigns_unchanged']=True;e['budgets_after']=budgets(list(FUND))
  e.update(status='verified',after={str(cid):final[str(cid)]for cid in [ARCHIVE]+list(FUND)},total_funded_cny=sum(x['amount_cny']for x in e['funding']if x['status']=='verified'),verified_at=stamp(),completed_at=stamp());save()
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid,cp in e['after'].items():
   key=ROOT+':campaign:'+cid;rec=dict(status='verified',verified_at=e['verified_at'],before=e['before'][cid],after=cp,execution_key=ROOT+':execution');c.put(key,rec);reg[cid]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  print(json.dumps({k:e[k]for k in('status','total_funded_cny','wb_writes','price_writes','bid_writes','stock_writes','telegram_calls','other_campaigns_unchanged','prices_unchanged','budgets_after')}))
 except Exception as ex:
  e.update(status='uncertain'if any((c.get(k)or{}).get('status')in('submitting','uncertain','accepted')for k in e['steps'].values())else'partial'if e['wb_writes']else'blocked',reason=str(ex)[:450],completed_at=stamp());save();raise
if __name__=='__main__':main()
