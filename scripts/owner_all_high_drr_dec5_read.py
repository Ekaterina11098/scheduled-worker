"""Read all China campaigns and complete December4 risk review; no business writes."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_all_high_drr:2026-12-05:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':collection'):print('Existing one-shot read; inspect result');return
 e=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 validate_identity(c,WB());original=requests.sessions.Session.request;lastquote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and p.endswith('/telegram_api_cache')and m in('GET','POST')
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/api/advert/v4/fullstats','/adv/v3/fullstats','/adv/v1/promotion/count','/api/advert/v1/config')or m=='POST'and p in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  assert private or read,'Read-only cabinet analysis';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  nonlocal lastquote
  delay=max(0,13-(time.monotonic()-lastquote))if path=='/api/advert/v1/bids/min'else 1
  if delay:time.sleep(delay)
  if path=='/api/advert/v1/bids/min':lastquote=time.monotonic()
  for attempt in range(3):
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:
    if attempt<2:time.sleep(5);continue
    raise ValueError('Read transport unavailable')from None
   if r.status_code==429 and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def stage(name,fn):
  try:e['data'][name]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:e['errors'][name]=str(ex)[:180]or type(ex).__name__
  save()
 try:
  stage('listing',lambda:api('advert-api.wildberries.ru','/adv/v1/promotion/count'))
  ids=sorted({n['advertId']for g in e['data']['listing']['data']['adverts']for n in g['advert_list']if g['status']in(9,11)or g['status']==7 and n.get('changeTime','')[:10]>='2026-12-04'})
  assert 0<len(ids)<=100;e['requested_ids']=ids;save()
  def states():
   rows=[]
   for start in range(0,len(ids),50):rows+=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']
   assert {s['id']for s in rows}==set(ids);return rows
  stage('campaigns',states)
  def stats(path,typed):
   out=[]
   for start in range(0,len(ids),50):
    raw=api('advert-api.wildberries.ru',path,params={('advertIds'if typed else'ids'):','.join(map(str,ids[start:start+50])),'beginDate':'2026-12-01','endDate':'2026-12-04'})
    out+=raw['rows']if typed else raw
   return out
  stage('v3',lambda:stats('/adv/v3/fullstats',False));stage('v4',lambda:stats('/api/advert/v4/fullstats',True))
  totals={}
  for r in e['data']['v4']['data']:
   if r['date']!='2026-12-04':continue
   t=totals.setdefault(str(r['advertId']),dict(cost=0,amount=0,orders=0,clicks=0,views=0,types={}))
   for k,f in [('cost','sum'),('amount','sumPrice'),('orders','orders'),('clicks','clicks'),('views','views')]:t[k]+=r.get(f,0)
   t['types'][r['conversionType']]=t['types'].get(r['conversionType'],0)+r['orders']
  high={int(cid)for cid,t in totals.items()if t['amount']>0 and t['cost']/t['amount']>.05}
  zero={int(cid)for cid,t in totals.items()if t['amount']==0 and t['cost']>0}
  reviewed=high|zero;cpmap={p['id']:p for p in e['data']['campaigns']['data']}
  assert reviewed<=set(cpmap);e.update(day4_totals=totals,high_ids=sorted(high),no_order_spend_ids=sorted(zero));save()
  stage('budgets',lambda:api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':[cid for cid in sorted(reviewed)if cpmap[cid]['status']in(9,11)]}))
  wanted={n['nm_id']for cid in reviewed for n in cpmap[cid]['nm_settings']}
  def prices():
   out=[]
   for off in range(0,10000,1000):
    rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];out.extend(g for g in rows if g['nmID']in wanted)
    if len(rows)<1000:break
   assert {g['nmID']for g in out}==wanted;return out
  stage('prices',prices)
  chars=[s['sizeID']for g in e['data']['prices']['data']for s in g['sizes']]
  for wh in(2126188,2373413):stage('stock_'+str(wh),lambda wh=wh:api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars}))
  def minima():
   quotes={};errors={}
   for cid in sorted(reviewed):
    cp=cpmap[cid]
    if cp['settings']['payment_type']!='cpc':continue
    ns=[n['nm_id']for n in cp['nm_settings']];zone='search'if cp['settings']['placements']['search']else'recommendation'
    try:quotes[str(cid)]=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=ns,payment_type='cpc',placement_types=[zone]))
    except Exception as ex:errors[str(cid)]=str(ex)[:160]
    e['partial_minima']=dict(quotes=quotes,errors=errors);save()
   return dict(quotes=quotes,errors=errors)
  stage('minima',minima)
  stage('msk',lambda:read_stock([g['vendorCode']for g in e['data']['prices']['data']],'msk'))
  def economics():
   old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');own=copy.deepcopy(old['own']);known={r['nm_id']for r in own['rows']};ar=c.get('china_agent:owner_bags2_funding_review:2026-12-05:v2:archive')
   for r in ar['rows']:
    if r['nm_id']not in known:own['rows'].append(r)
   prs=dict(rows=[dict(nm_id=g['nmID'],article=g['vendorCode'],seller_price=g['sizes'][0]['discountedPrice'])for g in e['data']['prices']['data']],observed_at=e['data']['prices']['observed_at'])
   result=model_rows(dict(products=own,prices=prs,stock=e['data']['msk']['data'],fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
   for r in ar['rows']:
    m=result['rows'].get(str(r['nm_id']))
    if m:m.update(older_own_sample=True,period_from=ar['period_from'],period_to=ar['period_to'],observed_at=ar['collected_at'])
   result['own']=own;return result
  stage('economics',economics)
  e.update(status='complete'if not e['errors']else'partial',observed_at=stamp());save();print(json.dumps(dict(status=e['status'],high=e['high_ids'],zero=e['no_order_spend_ids'],errors=e['errors'],wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
