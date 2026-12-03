"""Read every current China SKU's published stock and advertising coverage. No external writes."""
import json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_unadvertised:2026-12-03:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope and scope['owner_id']==5122667182 and scope['read_only']
 assert datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if(c.get(ROOT+':collection')or{}).get('status')=='complete':print('Existing complete read; no replay');return
 e=dict(status='collecting',started_at=stamp(),wb_writes=0,telegram_calls=0,moysklad_writes=0,errors={})
 def save():c.put(ROOT+':collection',e)
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  ms=u.hostname=='api.moysklad.ru'and m=='GET'
  wb=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config')or m=='POST'and u.path=='/api/advert/v1/bids/min')or u.hostname=='content-api.wildberries.ru'and m=='POST'and u.path in('/content/v2/get/cards/list','/content/v2/get/cards/trash')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/'))
  assert private or ms or wb,'Read-only inventory endpoint denied';return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  for attempt in range(3):
   time.sleep(.65)
   r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   if r.status_code==429 and attempt<2:time.sleep(30);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 try:
  save();validate_identity(c,WB());e['config']=api('advert-api.wildberries.ru','/api/advert/v1/config');assert e['config']['currency']=='CNY'
  count=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({v['advertId']for a in count['adverts']for v in a['advert_list']});e['campaign_count']=count;e['campaigns']=[]
  for start in range(0,len(ids),50):e['campaigns']+=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']
  e['missing_campaign_ids']=sorted(set(ids)-{x['id']for x in e['campaigns']});assert not e['missing_campaign_ids'],'Campaign coverage incomplete';e['campaigns_observed_at']=stamp();save()
  goods=[]
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];goods+=rows
   if len(rows)<1000:break
  else:raise ValueError('Price catalogue pagination incomplete')
  assert len({g['nmID']for g in goods})==len(goods);e['goods']=goods;e['goods_observed_at']=stamp();save()
  cards=[]
  for location in ('list','trash'):
   cursor={'limit':100};seen=set()
   try:
    for page in range(30):
     raw=api('content-api.wildberries.ru','/content/v2/get/cards/'+location,'POST',{'settings':{'sort':{'ascending':False},'cursor':cursor,'filter':{'withPhoto':-1}}})
     rows=raw.get('cards');assert isinstance(rows,list)
     for r in rows:
      assert r['nmID']not in seen,'Duplicate content page';seen.add(r['nmID']);cards.append({k:r.get(k)for k in('nmID','vendorCode','subjectID','dimensions','sizes')}|{'location':location})
     nxt=raw.get('cursor',{});total=nxt.get('total',len(rows))
     if total<100:break
     cursor={k:v for k,v in nxt.items()if k in('updatedAt','trashedAt','nmID')};cursor['limit']=100
     assert len(cursor)>1,'Content cursor absent'
    else:raise ValueError('Content pagination incomplete')
   except Exception as ex:e['errors']['cards:'+location]=str(ex)[:200]
  e['cards']=cards;e['cards_observed_at']=stamp();save()
  mapping={}
  for g in goods:
   for s in g['sizes']:mapping[s['sizeID']]=g['nmID']
  for g in cards:
   for s in g['sizes']or[]:
    assert s['chrtID']not in mapping or mapping[s['chrtID']]==g['nmID'],'Conflicting size identity';mapping[s['chrtID']]=g['nmID']
  e['size_to_nm']={str(k):v for k,v in mapping.items()};e['warehouses']=api('marketplace-api.wildberries.ru','/api/v3/warehouses');e['stocks']={};chars=sorted(mapping)
  for w in e['warehouses']:
   rows=[]
   for start in range(0,len(chars),1000):
    page=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),'POST',{'chrtIds':chars[start:start+1000]})['stocks'];assert all(x['chrtId']in mapping and type(x['amount'])is int and x['amount']>=0 for x in page);rows+=page
   assert len({x['chrtId']for x in rows})==len(rows);e['stocks'][str(w['id'])]={'stocks':rows,'missing_size_ids':sorted(set(chars)-{x['chrtId']for x in rows})};save()
  e['stocks_observed_at']=stamp();positive={mapping[x['chrtId']]for v in e['stocks'].values()for x in v['stocks']if x['amount']>0}
  active={n['nm_id']for cpn in e['campaigns']if cpn['status']==9 for n in cpn.get('nm_settings',[])};paused={n['nm_id']for cpn in e['campaigns']if cpn['status']==11 for n in cpn.get('nm_settings',[])}
  e.update(positive_nm_ids=sorted(positive),unadvertised_nm_ids=sorted(positive-active),only_paused_nm_ids=sorted(positive-active&paused))
  catalogue={g['nmID']:g['vendorCode']for g in cards}|{g['nmID']:g['vendorCode']for g in goods};arts=list(dict.fromkeys(catalogue[nm]for nm in positive-active if nm in catalogue))
  for role in ('msk','guangzhou'):
   if not arts:break
   try:st=read_stock(arts,role);assert st['cost_currency']=='CNY';e[role]=st
   except Exception as ex:e['errors'][role]=str(ex)[:200]
   save()
  e['category_minimums']={}
  quotes=scope.get('quote_campaigns',[])
  for cid,zone in quotes:
   cp=next((x for x in e['campaigns']if x['id']==cid),None)
   if not cp or not cp['nm_settings']:continue
   try:
    peer=cp['nm_settings'][0]['nm_id'];e['category_minimums'][str(cid)]=api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',{'advert_id':cid,'nm_ids':[peer],'payment_type':'cpc','placement_types':[zone]})
   except Exception as ex:e['errors']['quote:'+str(cid)]=str(ex)[:200]
   save()
   if(cid,zone)!=tuple(quotes[-1]):time.sleep(12)
  e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],cards=len(cards),prices=len(goods),positive=len(positive),without_active=len(positive-active),errors=e['errors'],wb_writes=0,telegram_calls=0)))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:300],completed_at=stamp());save();raise
if __name__=='__main__':main()

