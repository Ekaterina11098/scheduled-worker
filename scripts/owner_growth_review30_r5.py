"""Owner30Nov proposal audit: bounded reads ONLY, no WB/MS/TG mutations."""
import os,json,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
ROOT='china_agent:owner_growth_review30:r5'
def now():return datetime.now(timezone.utc).isoformat()
def allowed(method,url,body):
 p=urlparse(url);h=p.hostname;s=p.path
 if h=='abxgjoqlddhtcmjcjwxw.supabase.co':
  return s=='/rest/v1/telegram_api_cache'and method in('GET','POST')and(method=='GET'or body.get('cache_key')==ROOT+':reads')
 if h=='advert-api.wildberries.ru':
  return method=='GET'and s in('/api/advert/v2/adverts','/adv/v3/fullstats','/api/advert/v1/config')or method=='POST'and s in('/api/advert/v2/budget','/api/advert/v1/bids/min')
 if h=='discounts-prices-api.wildberries.ru':return method=='GET'and s=='/api/v2/list/goods/filter'
 if h=='marketplace-api.wildberries.ru':return method=='GET'and s=='/api/v3/warehouses'or method=='POST'and s in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
 return False
def run():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker'
 sb=os.environ['SUPABASE_URL'].rstrip('/');assert sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sess=requests.Session();calls=[]
 def req(method,url,body=None,params=None):
  assert allowed(method,url,body),'read-only scope'
  db=url.startswith(sb+'/');token=os.environ['SUPABASE_SECRET_KEY']if db else os.environ['WB_TOKEN_3']
  headers={'Authorization':('Bearer 'if db else'')+token,'Cache-Control':'no-cache'}
  if db:headers.update(apikey=token,Prefer='resolution=ignore-duplicates,return=representation')
  for attempt in range(2):
   r=sess.request(method,url,headers=headers,json=body,params=params,timeout=(10,60))
   if r.status_code==429 and attempt==0:
    delay=min(65,max(5,float(r.headers.get('Retry-After')or 60)));time.sleep(delay);continue
   if r.status_code>=500 and attempt==0:time.sleep(4);continue
   calls.append(dict(method=method,path=urlparse(url).path,status=r.status_code,at=now()))
   if not r.ok:raise RuntimeError(urlparse(url).path+' HTTP '+str(r.status_code))
   return r.json()if r.content else None
 def get(key):
  a=req('GET',sb+'/rest/v1/telegram_api_cache',params={'cache_key':'eq.'+key,'select':'payload'});return a[0]['payload']if a else None
 old=get(ROOT+':reads')
 if old:
  print(json.dumps({'status':'already_saved','observed_at':old['completed_at'],'wb_writes':0,'telegram_calls':0}));return
 base=get('china_agent:advertising_full_growth:2026-11-30:v1:inputs')
 ids=sorted(c['id']for c in base['campaigns']if c['status']in(9,11))
 out={'status':'collecting','created_at':now(),'wb_writes':0,'ms_writes':0,'telegram_calls':0,'period_from':'2026-11-27','period_to':'2026-11-30','completed_period_to':'2026-11-29'}
 out['campaigns']=req('GET','https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})
 active=[c['id']for c in out['campaigns']['adverts']if c['status']==9]
 out['budgets']=req('POST','https://advert-api.wildberries.ru/api/advert/v2/budget',{'advertIds':active})
 out['prices']=req('GET','https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',params={'limit':1000,'offset':0})
 rows=out['prices']['data']['listGoods'];assert len(rows)<1000,'No incomplete price page'
 sizes=sorted({s['sizeID']for p in rows for s in p['sizes']if p['currencyIsoCode4217']=='CNY'});assert len(sizes)<=1000
 out['warehouses']=req('GET','https://marketplace-api.wildberries.ru/api/v3/warehouses')
 out['published_stock']=req('POST','https://marketplace-api.wildberries.ru/api/v3/stocks/2126188',{'chrtIds':sizes})
 out['published_stock_gua']=req('POST','https://marketplace-api.wildberries.ru/api/v3/stocks/2373413',{'chrtIds':sizes})
 time.sleep(2)
 out['stats']=req('GET','https://advert-api.wildberries.ru/adv/v3/fullstats',params={'ids':','.join(map(str,ids)),'beginDate':'2026-11-27','endDate':'2026-11-30'})
 out['config']=req('GET','https://advert-api.wildberries.ru/api/advert/v1/config')
 out['minimums']={}
 for cid,typ in[(42068186,'search'),(41055480,'recommendation')]:
  cp=next(c for c in out['campaigns']['adverts']if c['id']==cid)
  nm=next(n['nm_id']for n in cp['nm_settings']if n['subject']['id']==(61 if cid==42068186 else 50))
  time.sleep(2)
  out['minimums'][str(cid)]=req('POST','https://advert-api.wildberries.ru/api/advert/v1/bids/min',{'advert_id':cid,'nm_ids':[nm],'payment_type':'cpc','placement_types':[typ]})
 out.update(status='complete',completed_at=now(),calls=list(calls))
 req('POST',sb+'/rest/v1/telegram_api_cache',{'cache_key':ROOT+':reads','payload':out,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},params={'on_conflict':'cache_key'})
 saved=get(ROOT+':reads');assert saved==out,'Saved audit mismatch'
 print(json.dumps({'status':'complete','completed_at':out['completed_at'],'campaigns':len(out['campaigns']['adverts']),'prices':len(rows),'wb_writes':0,'ms_writes':0,'telegram_calls':0}))
if __name__=='__main__':run()
