"""Read-only additional evening candidates; no WB mutation and no Telegram."""
import os,json,time
from datetime import datetime,timezone
import requests
from china_moysklad_read import read_stock
ROOT='china_agent:owner_monday53_preflight:2026-11-30:v1'
TARGETS={"1473243898":"119-NoelBag-darkblack","1473243906":"51-NoelBag-green","1473243910":"58-NoelBag-brown","1473243915":"63-NoelBag-zdarkblue","1473244337":"177-AngelaBag-brown","1473244338":"208-AngelaBag-black"}
TARGETS={int(k):v for k,v in TARGETS.items()}
def now():return datetime.now(timezone.utc).isoformat()
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];session=requests.Session();headers={'apikey':sec,'Authorization':'Bearer '+sec}
 def dbget(key):
  r=session.get(base+'/rest/v1/telegram_api_cache',headers=headers,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();return r.json()[0]['payload']
 def wb(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  assert (method=='GET' and host=='advert-api.wildberries.ru' and path in ['/api/advert/v2/adverts','/adv/v3/fullstats','/api/advert/v1/config','/adv/v1/budget']) or (method=='POST' and host=='advert-api.wildberries.ru' and path=='/api/advert/v1/bids/min') or (method=='GET' and host=='discounts-prices-api.wildberries.ru' and path=='/api/v2/list/goods/filter') or (method=='POST' and host=='marketplace-api.wildberries.ru' and path=='/api/v3/stocks/2126188')
  for a in range(4):
   r=session.request(method,'https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},json=body,params=params,timeout=(10,55))
   if r.status_code==429 and a<3:time.sleep(12);continue
   if not r.ok:raise RuntimeError(path+' HTTP '+str(r.status_code))
   return r.json()
 source=dbget('china_agent:advertising_full_growth:2026-11-30:v1:inputs:midday')
 ids=[c['id'] for c in source['campaigns'] if c['status'] in [9,11]]
 camps=wb('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts']
 stats=wb('GET','/adv/v3/fullstats',params={'ids':','.join(map(str,ids)),'beginDate':'2026-11-23','endDate':'2026-11-30'})
 out={'status':'complete','observed_at':now(),'campaigns':camps,'stats':stats,'config':wb('GET','/api/advert/v1/config'),'prices':{},'published_stock':{},'minimums':{},'wb_writes':0,'telegram_calls':0}
 for nm,article in TARGETS.items():
  gs=wb('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':0,'filterNmID':nm},host='discounts-prices-api.wildberries.ru')['data']['listGoods']
  g=next(g for g in gs if g['nmID']==nm);assert g['vendorCode']==article and g['currencyIsoCode4217']=='CNY';out['prices'][str(nm)]=g
  out['published_stock'][str(nm)]=wb('POST','/api/v3/stocks/2126188',{'chrtIds':[s['sizeID'] for s in g['sizes']]},host='marketplace-api.wildberries.ru')
 for c in camps:
  ns=[n['nm_id'] for n in c['nm_settings'] if n['nm_id']==1473244338]
  if ns and c['status']==9 and c['id']!=42088552:
   zones=['search' if z=='search' else 'recommendation' for z,on in c['settings']['placements'].items() if on]
   out['minimums'][str(c['id'])]=wb('POST','/api/advert/v1/bids/min',{'advert_id':c['id'],'nm_ids':ns,'payment_type':'cpc','placement_types':zones})
 out['budgets']={str(c['id']):wb('GET','/adv/v1/budget',params={'id':c['id']}) for c in camps if c['status']==9 and any(n['nm_id']==1473244338 for n in c['nm_settings'])};out['stock_cogs']=read_stock(list(TARGETS.values()));out['economics']=source['economics'];out['completed_at']=now()
 h=dict(headers,Prefer='resolution=ignore-duplicates,return=representation')
 r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=h,json={'cache_key':ROOT,'payload':out,'updated_at':now(),'expires_at':'2027-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status()
 print(json.dumps({'status':'complete','wb_writes':0,'telegram_calls':0,'observed_at':out['completed_at']}))
if __name__=='__main__':main()
