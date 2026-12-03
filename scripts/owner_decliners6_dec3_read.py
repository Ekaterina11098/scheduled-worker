"""Read four selected products current orders, advertising, price and stock; no writes to business systems."""
import json,os,time
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_wb_evidence import normalize_funnel
ROOT='china_agent:owner_decliners6_diagnosis:2026-12-03:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request')
 assert scope and scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if(c.get(ROOT+':result')or{}).get('completed_at'):print('Existing completed observation; no replay');return
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  wb=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v3/fullstats','/api/advert/v1/config')or m=='POST'and u.path=='/api/advert/v2/budget')or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path in('/api/v3/orders','/api/v3/warehouses')or m=='POST'and u.path.startswith('/api/v3/stocks/'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'
  wb = wb or (u.hostname=='seller-analytics-api.wildberries.ru' and m=='POST' and u.path=='/api/analytics/v3/sales-funnel/products')
  assert private or wb,'Read-only four product endpoint guard';return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 e=dict(status='reading',started_at=stamp(),wb_writes=0,telegram_calls=0,errors={})
 def save():c.put(ROOT+':result',e)
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(.6);r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55),allow_redirects=False)
  assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 try:
  save();validate_identity(c,WB());wanted={i['nm']for i in scope['items']};end=datetime.now(timezone.utc).astimezone(ZoneInfo('Europe/Moscow')).replace(microsecond=0);e['cutoff_msk']=end.isoformat();e['orders']={}
  for offset in(0,1):
   cut=end-timedelta(days=offset);start=cut.replace(hour=0,minute=0,second=0);rows={};cursor=0
   for page in range(12):
    d=api('marketplace-api.wildberries.ru','/api/v3/orders',params={'limit':1000,'next':cursor,'dateFrom':int(start.timestamp()),'dateTo':int(cut.timestamp())});part=d.get('orders');assert isinstance(part,list)
    for r in part:
     if r['nmId']in wanted and start<=datetime.fromisoformat(r['createdAt'].replace('Z','+00:00'))<cut:rows[r['id']]={k:r.get(k)for k in('id','nmId','article','createdAt','convertedPrice','convertedCurrencyCode')}
    nxt=d.get('next')
    if not part or not nxt:break
    assert nxt!=cursor;cursor=nxt
   else:raise ValueError('Orders pagination incomplete')
   e['orders'][str(offset)]={'start_msk':start.isoformat(),'end_msk':cut.isoformat(),'rows':list(rows.values()),'observed_at':stamp()};save()
  e['config']=api('advert-api.wildberries.ru','/api/advert/v1/config');assert e['config']['currency']=='CNY'
  count=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({v['advertId']for a in count['adverts']for v in a['advert_list']});cs=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts'];e['campaigns']=[cp for cp in cs if any(n['nm_id']in wanted for n in cp['nm_settings'])];e['campaigns_observed_at']=stamp()
  live=[cp['id']for cp in e['campaigns']if cp['status']in(9,11)]
  e['budgets']=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':live})
  e['advertising']=api('advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':','.join(map(str,live)),'beginDate':'2026-11-26','endDate':str(end.date())});e['advertising_observed_at']=stamp();e['missing_live_stats']=sorted(set(live)-{cp['advertId']for cp in e['advertising']});save()
  e['prices']=[]
  for off in range(0,10000,1000):
   rows=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];e['prices'] +=[r for r in rows if r['nmID']in wanted]
   if len(rows)<1000:break
  assert {r['nmID']for r in e['prices']}==wanted
  e['warehouses']=api('marketplace-api.wildberries.ru','/api/v3/warehouses');e['stocks']={}
  chars=[s['sizeID']for r in e['prices']for s in r['sizes']]
  for wh in e['warehouses']:e['stocks'][str(wh['id'])]=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh['id']),'POST',{'chrtIds':chars})
  e['stocks_observed_at']=stamp();save()
  selected={'start':str(end.date()),'end':str(end.date())};past={'start':str((end-timedelta(days=1)).date()),'end':str((end-timedelta(days=1)).date())}
  body=dict(selectedPeriod=selected,pastPeriod=past,nmIds=sorted(wanted),brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy=dict(field='openCard',mode='desc'),limit=1000,offset=0)
  raw=api('seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body)
  assert raw['data']['currency']=='CNY'
  e['funnel']={'rows':normalize_funnel(raw['data']['products'],selected,past,ROOT+':funnel'),'observed_at':stamp(),'delay_hours':2,'past_is_full_day':True}
  assert {x['nm_id']for x in e['funnel']['rows']}==wanted
  e.update(status='complete'if not e['missing_live_stats']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],products=len(wanted),wb_writes=0,telegram_calls=0)))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:180],completed_at=stamp());save();raise
if __name__=='__main__':main()
