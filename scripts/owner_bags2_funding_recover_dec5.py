"""Recover exact saved own histories and evaluate funding; read-only, no invented priors."""
import copy,json,os,time,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_advertising_economic_review import model_rows
from china_budget_ready_model import assess_campaign
ROOT='china_agent:owner_bags2_funding_review:2026-12-05:v2'
CID=41055480
def main():
 c=Cache();scope=c.get('china_agent:owner_bags2_remove3:2026-12-05:v1:approval');assert scope['execution_authorized']and scope['owner_id']==5122667182 and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if c.get(ROOT+':review'):print('Existing review; inspect');return
 e=dict(status='reading',created_at=stamp(),wb_writes=0,telegram_calls=0);assert c.create(ROOT+':review',e)
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST')or m=='GET'and p.rsplit('/',1)[-1]in('business_agent_config','analytics_snapshots'))
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v3/fullstats')or m=='POST'and p=='/api/advert/v2/budget')
  assert private or read,'Read-only recovery';return original(session,method,url,*args,**kw)
 def api(path,method='GET',body=None,params=None):
  time.sleep(1);r=requests.request(method,'https://advert-api.wildberries.ru'+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 try:
  validate_identity(c,WB());requests.sessions.Session.request=guard
  prev=c.get('china_agent:owner_bags2_funding_review:2026-12-05:v1:collection');old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');ar=c.get(ROOT+':archive');removed=c.get('china_agent:owner_bags2_remove3:2026-12-05:v1:execution');assert removed['status']=='verified'
  cp=api('/api/advert/v2/adverts',params={'ids':str(CID)})['adverts'][0];assert projection(cp)==projection(removed['after']) and len(cp['nm_settings'])==47
  wanted={n['nm_id']for n in cp['nm_settings']}
  own=copy.deepcopy(old['own']);known={r['nm_id']for r in own['rows']}
  for r in ar['rows']:
   assert r['nm_id']not in known;own['rows'].append(r)
  stock=prev['data']['msk']['data'];assert stock['coverage_complete']and stock['cost_currency']=='CNY'and stock['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a'
  assert (datetime.now(timezone.utc)-datetime.fromisoformat(stock['observed_at'])).total_seconds()<7200
  pp=prev['data']['prices'];prs=dict(rows=[dict(nm_id=g['nmID'],article=g['vendorCode'],seller_price=g['sizes'][0]['discountedPrice'])for g in pp['data']],observed_at=pp['observed_at'])
  models=model_rows(dict(products=own,prices=prs,stock=stock,fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  mapping={s['sizeID']:g['nmID']for g in pp['data']for s in g['sizes']};pub=prev['data']['stock_msk'];seen={mapping[r['chrtId']]for r in pub['data']['stocks']};assert seen==wanted
  amounts={nm:sum(r['amount']for r in pub['data']['stocks']if mapping[r['chrtId']]==nm)for nm in wanted}
  for nm,m in models['rows'].items():
   m.update(published_stock=amounts[int(nm)],published_stock_observed_at=pub['observed_at'],warehouse_role='msk')
   if int(nm)not in known:m.update(period_from=ar['period_from'],period_to=ar['period_to'],observed_at=ar['collected_at'],older_own_sample=True,own_source_ref=ROOT+':archive')
  combined=copy.deepcopy(old['economics']);combined['rows'].update(models['rows'])
  raw=api('/adv/v3/fullstats',params={'ids':str(CID),'beginDate':'2026-12-02','endDate':'2026-12-04'});assert len(raw)==1 and raw[0]['advertId']==CID
  changes=[dict(cid=CID,kind='excluded',at=removed['verified_at']),dict(cid=CID,nm=1473244339,kind='bid',at='2026-12-04T07:34:43+00:00')]
  assessment=assess_campaign(cp,raw[0],combined,own,changes,['2026-12-02','2026-12-03','2026-12-04'],stamp())
  incomplete=[nm for nm in wanted if amounts[nm]>0 and not models['rows'].get(str(nm),{}).get('own_cogs_cny')]
  if incomplete:assessment.update(ready=False,status='unknown',reason='Exact member model incomplete',incomplete_nm_ids=incomplete)
  if models['missing']:assessment.update(ready=False,status='unknown',reason='Exact member model incomplete',missing=models['missing'])
  budget=api('/api/advert/v2/budget','POST',{'advertIds':[CID]})
  e.update(status='complete',assessment=assessment,models=models,restored_archive=ar,own=own,current_campaign=cp,current_budget=budget,prices=prs,stock=stock,raw_stats=raw[0],remaining_missing=incomplete,observed_at=stamp(),history_preserved=True,conditional_funding_authorized_cny=100,deposit_performed=False);c.put(ROOT+':review',e)
  print(json.dumps(dict(status=e['status'],ready=assessment['ready'],model_missing=models['missing'],reason=assessment['reason'],wb_writes=0,telegram_calls=0),ensure_ascii=False))
 except Exception as ex:e.update(status='failed',reason=type(ex).__name__+': '+str(ex)[:220]);c.put(ROOT+':review',e);raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
