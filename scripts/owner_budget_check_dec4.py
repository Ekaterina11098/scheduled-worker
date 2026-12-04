"""Fresh read-only review of the six conditional funding proposals. No WB mutations."""
import copy,json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
from china_advertising_economic_review import model_rows
from china_campaign_routes import guangzhou_models
from china_budget_ready_model import assess_campaign
from china_moysklad_read import read_stock
ROOT='china_agent:owner_package:2026-12-04:v1'
IDS=[40945478,41055480,41270309,41967612,42088552,42404474]
def main():
 c=Cache();a=c.get(ROOT+':approval');assert a['execution_authorized']and a['owner_id']==5122667182
 assert (c.get(ROOT+':execution')or{}).get('status')=='verified'
 key=ROOT+':conditional_budget_review:v3'
 if c.get(key):print('Existing review; no replay');return
 e=dict(status='collecting',created_at=stamp(),wb_writes=0,telegram_calls=0,campaigns={});assert c.create(key,e)
 def save():c.put(key,copy.deepcopy(e))
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and p.endswith('/telegram_api_cache'))
  ok=private or u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v3/fullstats')or m=='POST'and p=='/api/advert/v2/budget')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')or u.hostname=='content-api.wildberries.ru'and m=='POST'and p=='/content/v2/get/cards/list'
  assert ok,'Read-only transport';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(.8);r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 try:
  states=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,IDS))})['adverts'];assert {s['id']for s in states}==set(IDS)
  nids={n['nm_id']for s in states for n in s['nm_settings']};goods={}
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];goods.update({g['nmID']:g for g in rows if g['nmID']in nids})
   if len(rows)<1000:break
  assert set(goods)==nids;prs=[]
  for nm,g in goods.items():
   vs={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(vs)==1
   prs.append(dict(nm_id=nm,article=g['vendorCode'],seller_price=next(iter(vs)),size_ids=[s['sizeID']for s in g['sizes']]))
  prices=dict(rows=prs,observed_at=stamp());mapping={str(z):p['nm_id']for p in prs for z in p['size_ids']};pub={}
  for wh in (2126188,2373413):
   raw=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':list(map(int,mapping))});seen={mapping[str(r['chrtId'])]for r in raw['stocks']};assert seen<=nids
   pub[wh]=dict(raw=raw,warehouse_id=wh,size_to_nm=mapping,observed_at=stamp())
  amounts={wh:{nm:sum(r['amount']for r in pub[wh]['raw']['stocks']if mapping[str(r['chrtId'])]==nm)if any(mapping[str(r['chrtId'])]==nm for r in pub[wh]['raw']['stocks'])else None for nm in nids}for wh in pub}
  gua={nm for nm in nids if (amounts[2373413][nm]or 0)>0};msk=nids-gua
  old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');policy=c.get('china_agent:new_ad_economics_policy:v1');delivery=c.get('china_agent:expected_profit_delivery_model:v1')
  models=copy.deepcopy(old['economics']);models.setdefault('missing',{})
  if msk:
   pp=dict(prices,rows=[p for p in prs if p['nm_id']in msk]);stock=read_stock([p['article']for p in pp['rows']],'msk');assert stock['coverage_complete']and stock['cost_currency']=='CNY'
   mm=model_rows(dict(products=old['own'],prices=pp,stock=stock,fx=old['fx']),policy,delivery)
   for nm,m in mm['rows'].items():m.update(published_stock=amounts[2126188][int(nm)],published_stock_observed_at=pub[2126188]['observed_at'],warehouse_role='msk')
   models['rows'].update(mm['rows']);models['missing'].update(mm['missing']);e['msk_stock']=stock
  if gua:
   cards={};cursor={'limit':100}
   for page in range(20):
    raw=api('content-api.wildberries.ru','/content/v2/get/cards/list','POST',{'settings':{'cursor':cursor,'filter':{'withPhoto':-1}}})
    cards.update({r['nmID']:r for r in raw['cards']if r['nmID']in gua})
    if set(cards)==gua:break
    cc=raw.get('cursor',{});
    if cc.get('total',0)<100:break
    cursor={'limit':100,'updatedAt':cc['updatedAt'],'nmID':cc['nmID']}
   assert set(cards)==gua,'Exact GUA weights missing'
   route=copy.deepcopy(c.get('china_agent:campaign_economics_routes:v1')['campaigns']['41779660']);route['nm_ids']=sorted(gua)
   gp=dict(prices,rows=[p for p in prs if p['nm_id']in gua]);gs=read_stock([p['article']for p in gp['rows']],'guangzhou');assert gs['coverage_complete']and gs['cost_currency']=='CNY'
   gmapping={k:n for k,n in mapping.items()if n in gua};gpub=dict(pub[2373413],size_to_nm=gmapping,raw={'stocks':[r for r in pub[2373413]['raw']['stocks']if str(r['chrtId'])in gmapping]})
   ev=dict(stock=gs,cards={'rows':list(cards.values()),'observed_at':stamp()},published=gpub)
   gm=guangzhou_models(dict(old,prices=prices),route,ev,policy);models['rows'].update(gm['rows']);e['gua_evidence']=ev
  stats=api('advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':','.join(map(str,IDS)),'beginDate':'2026-12-01','endDate':'2026-12-03'})
  raw_byid={r['advertId']:r for r in stats};assert set(raw_byid)==set(IDS)
  cash=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':IDS})['adverts'];balances={r['advertId']:r['total']for r in cash}
  execution=c.get(ROOT+':execution');changes=[dict(cid=i['campaign_id'],nm=i['nm_id'],kind='bid'if i['kind']=='bid'else'excluded',at=i['verified_at'])for i in execution['items']if i['status']=='verified']
  # Every fresh seller price difference starts a new evaluation window; no history reset.
  oldp={p['nm_id']:p['seller_price']for p in old['prices']['rows']}
  changes += [dict(nm=p['nm_id'],kind='price',at=stamp())for p in prs if oldp.get(p['nm_id'])!=p['seller_price']]
  for s in states:
   assessment=assess_campaign(s,raw_byid[s['id']],models,old['own'],changes,['2026-12-01','2026-12-02','2026-12-03'],stamp())
   memberids={n['nm_id']for n in s['nm_settings']};paid=sum(n.get('sum',0)for d in raw_byid[s['id']]['days']for app in d.get('apps',[])for n in app.get('nms',[])if n['nmId']in memberids)
   incomplete=[nm for nm in memberids if not models['rows'].get(str(nm),{}).get('seller_price_cny')or (nm in msk and amounts[2126188][nm]is None)or ((amounts[2126188][nm]or 0)+(amounts[2373413][nm]or 0)>0 and not models['rows'].get(str(nm),{}).get('own_cogs_cny'))]
   if incomplete:assessment.update(ready=False,status='unknown',reason='Exact current route/cost incomplete',incomplete_nm_ids=incomplete)
   e['campaigns'][str(s['id'])]=dict(balance=balances[s['id']],current_composition_spend_3d=round(paid,2),assessment=assessment)
  e.update(status='complete',states=states,prices=prices,economics=models,budgets=cash,stats=stats,observed_at=stamp());save()
  print(json.dumps({cid:dict(balance=r['balance'],ready=r['assessment']['ready'],reason=r['assessment']['reason'])for cid,r in e['campaigns'].items()},ensure_ascii=False))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:250]or type(ex).__name__,completed_at=stamp());save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()