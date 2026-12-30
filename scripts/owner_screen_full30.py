"""Read-only additional evening candidates; no WB mutation and no Telegram."""
import os,json,time
from datetime import datetime,timezone
import requests
from china_moysklad_read import read_stock
ROOT='china_agent:owner_screen_full:2026-11-30:v1'
TARGETS={1473242579:"639-FreyaBag-lblue",1473242586:"664-MiraBag-Iblue",1473242587:"665-MiraBag-cream",1473242588:"666-MiraBag-pink",1473242589:"667-MiraBag-beige",1473242756:"84-CamilaBag-green",1473243092:"682-CalmiraBag-brown",1473243094:"684-CelineaBag-grey",1473243440:"28-FabiaBag-black",1473243442:"204-GiselleBag-brown",1473243444:"253-SadieBag-ginger",1473243452:"545-GazelBag-darkbrown",1473243819:"517-NoelBag-white",1473243820:"669-NoelBag-blue",1473243825:"52-NoelBag-fuchsia",1473243827:"56-NoelBag-cream",1473243890:"595-Noelbag-zblack",1473243891:"0-NoelBag-green",1473243894:"044-NoelBag-black",1473243897:"047-NoelBag-darkred",1473243898:"119-NoelBag-darkblack",1473243900:"596-NoelBag-zgrey",1473243901:"527-NoelBag-coffee",1473243903:"534-NoelBag-emerald",1473243904:"594-NoelBag-green",1473243905:"668-NoelBag-burgundy",1473243906:"51-NoelBag-green",1473243908:"55-NoelBag-green",1473243911:"59-NoelBag-grey",1473243912:"60-NoelBag-black",1473243913:"61-NoelBag-beige",1473243914:"043-NoelBag-brown",1473243918:"67-NoelBag-zginger",1473243919:"673-NoelBag-green",1473244337:"177-AngelaBag-brown",1473244340:"447-AngelaBag-burgundy",1473244342:"449-AngelaBag-chocolate",1473244343:"444-AngelaBag-khaki",1473244349:"601-JessicaBag-cream",1473244351:"620-AngelaBag-beige",1473244355:"575-AngelaBag-black",1473244360:"580-AngelaBag-green",1473244988:"024-SilviaBag-gray",1473245493:"142-ArinaBag-brown",1473245506:"585-ReginaBag-coffee",1473245513:"603-SamiraBag-blue",1535337769:"1-FurPanama-grey",1535337770:"2-FurPanama-black",1535337771:"3-FurPanama-coffee",1535337773:"5-FurPanama-beige",1535337778:"15-FurPanama-cream",1556488181:"Zont01-fio",1560230896:"58-4belts115-ginger",1560345284:"20-FurBigScarf-khaki",1560345286:"22-FurBigScarf-redrice",1560345290:"39-FurManizhka-black"}
def now():return datetime.now(timezone.utc).isoformat()
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];session=requests.Session();headers={'apikey':sec,**({} if (sec).startswith("sb_secret_") else {"Authorization": "Bearer " + (sec)})}
 def dbget(key):
  r=session.get(base+'/rest/v1/telegram_api_cache',headers=headers,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();return r.json()[0]['payload']
 def wb(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  assert (method=='GET' and host=='advert-api.wildberries.ru' and path in ['/api/advert/v2/adverts','/adv/v3/fullstats','/api/advert/v1/config']) or (method=='POST' and host=='advert-api.wildberries.ru' and path=='/api/advert/v1/bids/min') or (method=='GET' and host=='discounts-prices-api.wildberries.ru' and path=='/api/v2/list/goods/filter') or (method=='POST' and host=='marketplace-api.wildberries.ru' and path=='/api/v3/stocks/2126188')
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
 goods=[];offset=0
 while True:
  page=wb('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':offset},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];goods.extend(page)
  if len(page)<1000:break
  offset+=1000
 gs={g['nmID']:g for g in goods if g['nmID'] in TARGETS};assert set(gs)==set(TARGETS)
 chrts=[s['sizeID'] for g in gs.values() for s in g['sizes']]
 stockwb=wb('POST','/api/v3/stocks/2126188',{'chrtIds':chrts},host='marketplace-api.wildberries.ru');pub={s['chrtId']:s for s in stockwb['stocks']};assert set(pub)==set(chrts)
 for nm,article in TARGETS.items():
  g=gs[nm];assert g['vendorCode']==article and g['currencyIsoCode4217']=='CNY';out['prices'][str(nm)]=g
  out['published_stock'][str(nm)]={'stocks':[pub[s['sizeID']] for s in g['sizes']]}
 for c in camps:
  ns=[n['nm_id'] for n in c['nm_settings'] if n['nm_id'] in TARGETS]
  if ns and c['status']==9 and c['id']!=42088552:
   zones=['search' if z=='search' else 'recommendation' for z,on in c['settings']['placements'].items() if on]
   out['minimums'][str(c['id'])]=wb('POST','/api/advert/v1/bids/min',{'advert_id':c['id'],'nm_ids':ns,'payment_type':'cpc','placement_types':zones})
 out['addition_quotes']={}
 for cid,nms in [(40933588,[1473242587]),(41055480,[1473243452,1473243094]),(41967612,[1473243890]),(41270309,[1473243444])]:
  zone='search' if cid==41967612 else 'recommendation'
  try:out['addition_quotes'][str(cid)]=wb('POST','/api/advert/v1/bids/min',{'advert_id':cid,'nm_ids':nms,'payment_type':'cpc','placement_types':[zone]})
  except RuntimeError as ex:out['addition_quotes'][str(cid)]={'status':'unavailable_before_addition','error':str(ex),'nm_ids':nms,'placement':zone}
 out['stock_cogs']=read_stock(list(TARGETS.values()));out['economics']=source['economics'];out['completed_at']=now()
 h=dict(headers,Prefer='resolution=ignore-duplicates,return=representation')
 r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=h,json={'cache_key':ROOT,'payload':out,'updated_at':now(),'expires_at':'2027-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status()
 print(json.dumps({'status':'complete','wb_writes':0,'telegram_calls':0,'observed_at':out['completed_at']}))
if __name__=='__main__':main()
