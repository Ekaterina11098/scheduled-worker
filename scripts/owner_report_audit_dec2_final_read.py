"""Owner requested Nov30 cabinet growth review. Strict read-only WB/MS and exact candidate stock."""
import json,os,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
KEY='china_agent:owner_report_audit:2026-12-02:final:v1'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();ids=set()
 prior=c.get(KEY+':collection')
 if prior and prior['status']=='complete':print('Existing completed collection; no repeated polling');return
 validate_identity(c,WB());e=prior or dict(status='reading',started_at=stamp(),data={},errors={},wb_writes=0,moysklad_writes=0,telegram_calls=0)
 if not prior:assert c.create(KEY+':collection',e)
 original=requests.sessions.Session.request
 def guard(s,method,url,*a,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  wb=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v3/fullstats','/adv/v1/upd')or m=='POST'and u.path in('/api/advert/v1/bids/min','/api/advert/v2/budget')))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/')))
  content=u.hostname=='content-api.wildberries.ru' and m=='POST' and u.path=='/content/v2/get/cards/list'
  assert private or ms or wb or content,'Read-only scope';return original(s,m,url,*a,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(KEY+':collection',json.loads(json.dumps(e)))
 def stage(k,fn):
  if k in e['data']:return
  try:e['data'][k]=fn();e['errors'].pop(k,None)
  except Exception as ex:e['errors'][k]=str(ex)[:220]if isinstance(ex,(ValueError,RuntimeError,AssertionError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  time.sleep(1);r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 def prices():
  rows=[]
  for offset in range(0,4000,1000):
   pp=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params=dict(limit=1000,offset=offset))['data']['listGoods'];rows.extend(pp)
   if len(pp)<1000:break
  assert len(rows)>100;return dict(observed_at=stamp(),rows=rows)
 stage('prices',prices)
 stage('campaign_catalogue',lambda:dict(observed_at=stamp(),**api('advert-api.wildberries.ru','/adv/v1/promotion/count')))
 def campaigns():
  groups=e['data']['campaign_catalogue']['adverts'];wanted=sorted({n['advertId']for g in groups if g['status']in(9,11)for n in g['advert_list']});rows=[]
  for start in range(0,len(wanted),50):rows+=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,wanted[start:start+50]))})['adverts']
  assert {c['id']for c in rows}==set(wanted);return dict(observed_at=stamp(),adverts=rows)
 stage('campaigns',campaigns)
 def stats():
  known=[40811856,40933588,40945478,40945502,40964981,41055480,41155909,41187173,41270309,41296359,41296363,41298169,41325622,41325637,41332083,41413113,41680341,41680449,41756218,41779660,41967612,42022679,42068146,42068186,42068228,42068265,42088552,42404474];active=[z['id']for z in e['data']['campaigns']['adverts']];wanted=sorted(set(known)|set(active));rows=[]
  for start in range(0,len(wanted),50):rows+=api('advert-api.wildberries.ru','/adv/v3/fullstats',params=dict(ids=','.join(map(str,wanted[start:start+50])),beginDate='2026-11-29',endDate='2026-12-01'))
  return dict(observed_at=stamp(),period_from='2026-11-29',period_to='2026-12-01',requested_campaigns=wanted,rows=rows)
 stage('yesterday_stats',stats)
 stage('stock_msk',lambda:read_stock([z['vendorCode']for z in e['data']['prices']['rows']],'msk'))
 stage('stock_gua',lambda:read_stock([z['vendorCode']for z in e['data']['prices']['rows']],'guangzhou'))
 stage('warehouses',lambda:dict(observed_at=stamp(),rows=api('marketplace-api.wildberries.ru','/api/v3/warehouses')))
 def published():
  chars=sorted({z['sizeID']for g in e['data']['prices']['rows']for z in g['sizes']});out=[]
  for w in e['data']['warehouses']['rows']:
   if w.get('isDeleting'):continue
   out.append(dict(warehouse_id=w['id'],observed_at=stamp(),**api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),'POST',body={'chrtIds':chars})))
  return out
 stage('published',published)
 def quotes():
  out=[]
  for cid,zone in [(40933588,'recommendations'),(41055480,'recommendations'),(42068186,'search')]:
   cp=next(z for z in e['data']['campaigns']['adverts']if z['id']==cid);peer=cp['nm_settings'][0]['nm_id'];kind='search'if zone=='search'else'recommendation'
   try:out.append(dict(campaign_id=cid,peer_nm_id=peer,placement=zone,observed_at=stamp(),**api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',body=dict(advert_id=cid,nm_ids=[peer],payment_type='cpc',placement_types=[kind]))))
   except Exception as ex:out.append(dict(campaign_id=cid,peer_nm_id=peer,error=str(ex)[:180]))
  return out
 stage('peer_minimums',quotes)
 def cards():
  gua={r['article']:r for r in e['data']['stock_gua']['rows']}
  chosen={g['nmID']for g in e['data']['prices']['rows']if gua.get(g['vendorCode'],{}).get('stock',0)-gua.get(g['vendorCode'],{}).get('reserve',0)>0}
  chosen.add(1473245494)
  assert len(chosen)<60
  rows=[]
  for nm in sorted(chosen):
   data=api('content-api.wildberries.ru','/content/v2/get/cards/list','POST',body=dict(settings=dict(cursor=dict(limit=100),filter=dict(textSearch=str(nm),withPhoto=-1))))
   found=[x for x in data.get('cards',[])if x.get('nmID')==nm]
   assert len(found)==1,'Exact route card missing '+str(nm)
   rows.append({k:found[0].get(k)for k in('nmID','vendorCode','dimensions','sizes')})
  return dict(observed_at=stamp(),rows=rows)
 stage('gua_cards',cards)
 stage('cash_expense_updates',lambda:dict(observed_at=stamp(),rows=api('advert-api.wildberries.ru','/adv/v1/upd',params=dict(beginDate='2026-11-29',endDate='2026-12-01'))))
 stage('budgets',lambda:dict(observed_at=stamp(),**api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',body={'advertIds':[z['id']for z in e['data']['campaigns']['adverts']]})))
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0,moysklad_writes=0,telegram_calls=0)))
if __name__=='__main__':main()

