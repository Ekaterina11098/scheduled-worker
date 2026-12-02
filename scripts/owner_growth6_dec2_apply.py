"""Owner-scoped intraday experiment: exact SKU exclusion and six bid tests; no funds/TG."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_growth6:2026-12-02:v1'
def project(c):
 return {k:copy.deepcopy(c[k])for k in('id','status','currency','bid_type','settings')}|dict(nm_settings=sorted(copy.deepcopy(c['nm_settings']),key=lambda n:n['nm_id']))
def member(c,nm):return next((n for n in c['nm_settings']if n['nm_id']==nm),None)
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();auth=c.get(ROOT+':approval');base=c.get(ROOT+':baseline');assert auth and base
 def authority():
  assert c.get(ROOT+':approval')==auth and auth['execution_authorized']is True and auth['owner_id']==5122667182 and auth['manual_intraday_test']is True and auth['telegram_forbidden']is True and datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority();old=c.get(ROOT+':execution')
 if old:
  assert old['status']=='blocked'and old['wb_writes']==0 and not old['steps']and old['reason']=='/adv/v3/fullstats HTTP 429','Existing mutation or different failure; no replay'
 validate_identity(c,WB());e=dict(status='preflight',items=[dict(x,status='ready')for x in auth['specs']],steps={},wb_writes=0,telegram_calls=0,price_writes=0,stock_writes=0,funding_writes=0,created_at=stamp(),manual_intraday_test=True,completed_day_efficacy_proven=False)
 if old:
  e['previous_read_only_failure']=dict(status=old['status'],reason=old['reason'],created_at=old['created_at'],completed_at=old['completed_at'],wb_writes=0);c.put(ROOT+':execution',e)
 else:assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 original=requests.sessions.Session.request;permitted=None;lastquote=0
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats')or m=='POST'and u.path in('/api/advert/v1/bids/min','/api/advert/v2/budget')))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and u.path in('/api/v3/stocks/2126188','/api/v3/stocks/2373413'))
  write=u.hostname=='advert-api.wildberries.ru'and permitted==(m,u.path,kw.get('json'))
  assert private or ms or read or write,'Outside exact authorized scope';return original(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(method,path,body=None,params=None,host='advert-api.wildberries.ru',write=False):
  nonlocal lastquote
  if path=='/api/advert/v1/bids/min':
   wait=13-(time.monotonic()-lastquote)
   if wait>0:time.sleep(wait)
   lastquote=time.monotonic()
  else:time.sleep(1)
  if write:authority();assert permitted==(method,path,body);e['wb_writes']+=1;save()
  for attempt in range(1 if write else 2):
   r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache'},timeout=(10,55))
   if r.status_code==429 and not write and attempt==0:
    cooldown=max(60,float(r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or 60));assert cooldown<=300,'Read cooldown too long';e['read_cooldown']=dict(path=path,seconds=cooldown,observed_at=stamp());save();time.sleep(cooldown);continue
   break
  if not r.ok:
   if write:e['rejected_response']=dict(status=r.status_code,path=path,body=r.text[:1000]);save()
   raise ValueError(path+' HTTP '+str(r.status_code))
  return r.json()if r.content else None
 def states(ids):
  out={str(x['id']):x for x in api('GET','/api/advert/v2/adverts',params=dict(ids=','.join(map(str,ids))))['adverts']};assert set(out)==set(map(str,ids));return out
 def same(a,b):return {k:project(v)for k,v in a.items()}=={k:project(v)for k,v in b.items()}
 def prices():
  out={}
  for off in range(0,5000,1000):
   part=api('GET','/api/v2/list/goods/filter',params=dict(limit=1000,offset=off),host='discounts-prices-api.wildberries.ru')['data']['listGoods'];out.update({str(x['nmID']):x for x in part})
   if len(part)<1000:break
  else:raise ValueError('Price catalogue incomplete')
  assert all(x['currencyIsoCode4217']=='CNY'for x in out.values());return out
 def readback(expected):
  for delay in(0,2,4,8,12):
   if delay:time.sleep(delay)
   after=states(ids)
   if same(after,expected):return after
  raise ValueError('Readback mismatch; never repeat mutation')
 def submit(label,path,body,expected):
  nonlocal permitted,cs
  authority();assert same(states(ids),cs),'Concurrent campaign change'
  key=ROOT+':step:'+label;step=dict(status='submitting',before=copy.deepcopy(cs),request=dict(method='PATCH',path=path,body=body),submitted_at=stamp(),manual_intraday_test=True);assert c.create(key,step),'Never replay'
  e['steps'][label]=key;save();permitted=('PATCH',path,body)
  try:step['response']=api('PATCH',path,body,write=True);step['status']='accepted';c.put(key,step)
  except Exception:
   step.update(status='rejected'if e.get('rejected_response')else'uncertain',response=e.get('rejected_response'));c.put(key,step);raise
  finally:permitted=None
  cs=readback(expected);step.update(status='verified',after=copy.deepcopy(cs),verified_at=stamp());c.put(key,step)
 try:
  cat=api('GET','/adv/v1/promotion/count');ids=sorted({x['advertId']for g in cat['adverts']if g['status']in(9,11)for x in g['advert_list']});cs=states(ids);before=copy.deepcopy(cs);e['before']=before
  cfg=api('GET','/api/advert/v1/config');assert cfg['currency']=='CNY';e['config']=cfg;pr=prices();e['prices_before']=pr
  cids=sorted({i['campaign_id']for i in e['items']});raw=api('GET','/adv/v3/fullstats',params=dict(ids=','.join(map(str,cids)),beginDate='2026-11-27',endDate='2026-12-02'));stats={x['advertId']:x for x in raw};e['fresh_statistics']=raw
  arts=[i['article']for i in e['items']];st=read_stock(arts,'msk');assert st['coverage_complete']and st['cost_currency']=='CNY';e['stock_msk']=st;sm={x['article']:x for x in st['rows']}
  chars=sorted({z['sizeID']for i in e['items']for z in pr[str(i['nm_id'])]['sizes']});pub={}
  for wh in(2126188,2373413):pub[str(wh)]={str(x['chrtId']):x['amount']for x in api('POST','/api/v3/stocks/'+str(wh),dict(chrtIds=chars),host='marketplace-api.wildberries.ru')['stocks']}
  e['published_stock']=pub;e['models_fresh']={}
  for i in e['items']:
   try:
    cid=str(i['campaign_id']);nm=i['nm_id'];cp=cs[cid];n=member(cp,nm);p=pr[str(nm)];assert p['vendorCode']==i['article']and cp['status']==9 and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'
    if i['kind']=='exclude'and not n:i['status']='already_done';continue
    assert n;oldbid=n['bids_kopecks'][i['placement']]
    if i['kind']=='bid'and oldbid==i['target_minor']:i['status']='already_done';continue
    assert oldbid==i['old_minor'],'Current bid differs from approved plan';assert p==base['prices'][str(nm)],'Price changed since proposal'
    if i['kind']=='exclude':
     assert cp.get('restrictions',{}).get('can_change_nms')and len(cp['nm_settings'])>1
     paid=[r for day in stats[i['campaign_id']]['days']for app in day['apps']for r in app['nms']if r['nmId']==nm]
     assert sum(r.get('orders',0)for r in paid)==0,'New order attribution; exclusion needs reassessment'
     i['fresh_cost_check']=dict(spend=sum(r.get('sum',0)for r in paid),clicks=sum(r.get('clicks',0)for r in paid),orders=0);continue
    assert cp['settings']['placements'][i['placement']]and i['target_minor']%cfg['cpcStep']==0 and i['target_minor']<=cfg['cpcMaxBid']
    b=base['models'][str(nm)];assert b['warehouse_role']=='msk';stock=sm[i['article']];price=p['sizes'][0]['discountedPrice'];assert all(x['discountedPrice']==price for x in p['sizes']);cost=stock['price']/100;assert cost>0
    published=sum(pub[str(wh)].get(str(x['sizeID']),0)for wh in(2126188,2373413)for x in p['sizes']);free=stock['stock']-stock['reserve'];assert free>0 and published>0
    own=base['own'].get(str(nm),{});delivery=max(b['logistics_cny'],(own.get('average_delivery_cost')or 0)/b['fx_rub_per_cny']);reverse=(own.get('backwardlogisticsum')or 0)/b['sample_size']/b['fx_rub_per_cny']if b.get('sample_size')else 0
    margin=b['buyout']*(price*(1-(b['commission_pct']+b['tax_pct']+b['payment_reserve_pct'])/100)-cost)-delivery-reverse;assert margin>0
    ownrows=[r for day in stats[i['campaign_id']]['days']if day['date'][:10]=='2026-12-02'for app in day['apps']for r in app['nms']if r['nmId']==nm];clicks=sum(r.get('clicks',0)for r in ownrows);orders=sum(r.get('orders',0)for r in ownrows);amount=sum(r.get('sum_price',0)for r in ownrows);assert clicks>0 and orders>0 and amount>0
    trialcost=i['target_minor']/100*clicks;scenario=trialcost/amount*100;assert scenario<=5,'Fresh intraday target scenario exceeds5%';assert margin>max(price*.05,trialcost/orders),'Target economics no longer sufficient'
    m=dict(price=price,cost=cost,buyout=b['buyout'],sample=b.get('sample_size'),margin=margin,stock_free=free,published=published,clicks=clicks,orders=orders,amount=amount,target_scenario_drr_pct=scenario,target_cost_per_order=trialcost/orders,preliminary=True,manual_intraday_test=True);e['models_fresh'][str(nm)]=m;i['fresh_economics']=m
   except(AssertionError,KeyError,ValueError,TypeError)as ex:i.update(status='blocked',reason=str(ex)or type(ex).__name__)
  for cid in cids:
   selected=[i for i in e['items']if i['campaign_id']==cid and i['status']=='ready']
   if not selected:continue
   zone=selected[0]['placement'];typ='search'if zone=='search'else'recommendation';q=api('POST','/api/advert/v1/bids/min',dict(advert_id=cid,nm_ids=[i['nm_id']for i in selected],payment_type='cpc',placement_types=[typ]));vals={x['nm_id']:next(v['value']for v in x['bids']if v['type']==typ and v['currency']=='CNY')for x in q['bids']}
   for i in selected:
    i['minimum_minor']=vals[i['nm_id']]
    if i['kind']=='bid':assert vals[i['nm_id']]<=i['target_minor'],'Minimum above approved target'
    else:assert vals[i['nm_id']]==i['old_minor'],'Exclusion no longer at minimum'
  assert same(states(ids),cs);assert prices()==pr,'Price changed during preflight';e['preflight_completed_at']=stamp();save()
  for i in e['items']:
   if i['kind']!='exclude'or i['status']!='ready':continue
   expected=copy.deepcopy(cs);expected[str(i['campaign_id'])]['nm_settings']=[n for n in expected[str(i['campaign_id'])]['nm_settings']if n['nm_id']!=i['nm_id']]
   submit('exclude','/adv/v0/auction/nms',dict(nms=[dict(advert_id=i['campaign_id'],nms=dict(add=[],delete=[i['nm_id']]))]),expected);i.update(status='verified',verified_at=stamp());save()
  selected=[i for i in e['items']if i['kind']=='bid'and i['status']=='ready']
  if selected:
   expected=copy.deepcopy(cs)
   for i in selected:member(expected[str(i['campaign_id'])],i['nm_id'])['bids_kopecks'][i['placement']]=i['target_minor']
   body=dict(bids=[dict(advert_id=cid,nm_bids=[dict(nm_id=i['nm_id'],bid_kopecks=i['target_minor'],placement=i['placement'])for i in selected if i['campaign_id']==cid])for cid in sorted({i['campaign_id']for i in selected})]);submit('bids','/api/advert/v1/bids',body,expected)
   for i in selected:i.update(status='verified',verified_at=stamp())
   save()
  final=states(ids);assert same(final,cs);e['after']=final;e['prices_after']=prices();e['prices_unchanged']=e['prices_after']==pr;e['other_campaigns_unchanged']=all(project(before[k])==project(final[k])for k in before if int(k)not in cids)
  e.update(status='verified'if all(i['status']in('verified','already_done')for i in e['items'])else'partial',completed_at=stamp(),verified_count=sum(i['status']=='verified'for i in e['items']),already_done_count=sum(i['status']=='already_done'for i in e['items']));save()
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in cids:
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',verified_at=stamp(),before=before[str(cid)],after=final[str(cid)],execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg);print(json.dumps(dict(status=e['status'],verified=e['verified_count'],already_done=e['already_done_count'],wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:
  e.update(status='uncertain'if any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())else'partial'if e['wb_writes']else'blocked',reason=str(ex)[:350],completed_at=stamp());save();raise
if __name__=='__main__':main()

