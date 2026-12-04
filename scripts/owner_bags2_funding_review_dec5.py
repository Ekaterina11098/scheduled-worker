"""Read one newly launched search campaign only; no business writes."""
import os,time,json,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
from china_budget_ready_model import assess_campaign
from china_analytic_dialog import Analyst,reading,allowed_read
ROOT='china_agent:owner_bags2_funding_review:2026-12-05:v1'
CID=41055480
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':collection'):print('Existing one-shot read; inspect result');return
 e=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
 validate_identity(c,WB());original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and p.endswith('/telegram_api_cache')and m in('GET','POST')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/api/advert/v4/fullstats','/adv/v3/fullstats')or m=='POST'and p=='/api/advert/v2/budget'and kw.get('json')=={'advertIds':[CID]})or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p=='/api/v3/stocks/2126188'
  read=read or u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='mcp.mpstats.io'and allowed_read(m,url,kw.get('json'))
  assert private or read,'Read-only scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1)
  for attempt in range(3):
   r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   if r.status_code==429 and attempt<2:time.sleep(20);continue
   assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def stage(name,fn):
  try:e['data'][name]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:e['errors'][name]=str(ex)[:180]or type(ex).__name__
  c.put(ROOT+':collection',e)
 try:
  stage('campaign',lambda:api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':str(CID)}))
  cp=e['data']['campaign']['data']['adverts'][0];assert cp['id']==CID and cp['currency']=='CNY'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=False,recommendations=True)
  wanted={n['nm_id']for n in cp['nm_settings']};assert len(wanted)==47 and not wanted.intersection({1473244339,1473243452,1473245495}) and 1473243444 in wanted
  stage('budgets',lambda:api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':[CID]}))
  stage('advertising',lambda:api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':str(CID),'beginDate':'2026-12-02','endDate':'2026-12-04'}))
  def prices():
   out=[]
   for off in range(0,10000,1000):
    rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];out.extend(g for g in rows if g['nmID']in wanted)
    if len(rows)<1000:break
   assert {g['nmID']for g in out}==wanted;return out
  stage('prices',prices)
  chars=sorted({s['sizeID']for g in e['data']['prices']['data']for s in g['sizes']})
  stage('stock_msk',lambda:api('marketplace-api.wildberries.ru','/api/v3/stocks/2126188','POST',{'chrtIds':chars}))
  stage('msk',lambda:read_stock([g['vendorCode']for g in e['data']['prices']['data']],'msk'))
  def own_data():
   from datetime import date
   with reading():result=Analyst(None,{},[]).collect('products',[],date(2026,11,5),date(2026,12,4))
   result.update(observed_at=stamp(),period_from='2026-11-05',period_to='2026-12-04')
   return result
  stage('own',own_data)
  def earlier():
   from datetime import date
   needed=wanted-{r['nm_id']for r in e['data']['own']['data']['rows']}
   if not needed:return dict(rows=[],needed=[])
   with reading():result=Analyst(None,{},[]).collect('products',sorted(needed),date(2026,10,6),date(2026,11,4))
   result.update(observed_at=stamp(),period_from='2026-10-06',period_to='2026-11-04',needed=sorted(needed))
   return result
  stage('earlier_own',earlier)
  def economics():
   import copy
   old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs')
   own=copy.deepcopy(e['data']['own']['data']);byid={r['nm_id']:r for r in own['rows']}
   restored=[]
   for r in e['data']['earlier_own']['data']['rows']:
    if r['nm_id']not in byid:own['rows'].append(r);restored.append(r['nm_id'])
   prs=dict(rows=[dict(nm_id=g['nmID'],article=g['vendorCode'],seller_price=g['sizes'][0]['discountedPrice'])for g in e['data']['prices']['data']],observed_at=stamp())
   st=e['data']['msk']['data'];assert st['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a'and st['cost_currency']=='CNY'and st['coverage_complete']
   models=model_rows(dict(products=own,prices=prs,stock=st,fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
   mapping={sz['sizeID']:g['nmID']for g in e['data']['prices']['data']for sz in g['sizes']}
   amounts={nm:sum(r['amount']for r in e['data']['stock_msk']['data']['stocks']if mapping[r['chrtId']]==nm)for nm in wanted}
   for nm,m in models['rows'].items():
    m.update(published_stock=amounts[int(nm)],published_stock_observed_at=e['data']['stock_msk']['observed_at'],warehouse_role='msk')
    if int(nm)in restored:m.update(period_from='2026-10-06',period_to='2026-11-04',older_own_sample=True)
   combined=copy.deepcopy(old['economics']);combined['rows'].update(models['rows'])
   changes=[dict(cid=CID,nm=1473244339,kind='bid',at='2026-12-04T07:34:43+00:00'),dict(cid=CID,kind='excluded',at=c.get('china_agent:owner_bags2_remove3:2026-12-05:v1:execution')['verified_at'])]
   raw=api('advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':str(CID),'beginDate':'2026-12-02','endDate':'2026-12-04'});assert len(raw)==1 and raw[0]['advertId']==CID
   assessment=assess_campaign(cp,raw[0],combined,own,changes,['2026-12-02','2026-12-03','2026-12-04'],stamp())
   incomplete=[nm for nm in wanted if not models['rows'].get(str(nm),{}).get('own_cogs_cny')and amounts[nm]>0 or amounts[nm]is None]
   if incomplete:assessment.update(ready=False,status='unknown',reason='Exact current own buyout or cost missing',incomplete_nm_ids=incomplete)
   return dict(models=models,assessment=assessment,restored_from_earlier=restored,earlier_window=['2026-10-06','2026-11-04'],remaining_unknown=incomplete,raw_stats=raw[0],prices=prs,own=own)
  stage('economics',economics)
  e.update(status='complete'if not e['errors']else'partial',observed_at=stamp());c.put(ROOT+':collection',e);print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
