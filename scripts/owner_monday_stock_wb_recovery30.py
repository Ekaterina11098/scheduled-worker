"""Recover only partial WBstock coverage; reuse all completed orders and physical reads."""
import os,json,time,copy
from datetime import datetime,timezone
import requests
BASEKEY='china_agent:owner_monday_stock_compare:2026-11-30:v1';KEY=BASEKEY+':wb-recovery'
def now():return datetime.now(timezone.utc).isoformat()
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 s=requests.Session();base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];h={'apikey':sec,**({} if (sec).startswith("sb_secret_") else {"Authorization": "Bearer " + (sec)})}
 def read(k):
  r=s.get(base+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.'+k,'select':'payload'},timeout=(10,60));r.raise_for_status();rs=r.json();return rs[0]['payload'] if rs else None
 if read(KEY):print('Saved stock recovery reused');return
 d=read(BASEKEY);assert d['status']=='complete'
 def wb(method,path,params=None,body=None,host='marketplace-api.wildberries.ru'):
  assert (method=='GET' and host=='discounts-prices-api.wildberries.ru' and path=='/api/v2/list/goods/filter') or(method=='POST' and host=='marketplace-api.wildberries.ru' and path.startswith('/api/v3/stocks/'))
  for i in range(4):
   r=s.request(method,'https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},params=params,json=body,timeout=(10,55))
   if r.status_code==429 and i<3:time.sleep(15);continue
   if not r.ok:raise RuntimeError(path+' HTTP '+str(r.status_code))
   return r.json()
 wanted={nm for r in d['rows'] for nm in r['current_nm_ids']};goods={};offset=0
 while True:
  part=wb('GET','/api/v2/list/goods/filter',{'limit':1000,'offset':offset},host='discounts-prices-api.wildberries.ru')['data']['listGoods']
  goods.update({g['nmID']:g for g in part if g['nmID'] in wanted})
  if len(part)<1000:break
  offset+=1000
 chrtids=sorted({z['sizeID'] for g in goods.values() for z in g['sizes']});maps={};errors={}
 for w in d['wb_warehouses']:
  try:
   rows=[]
   for start in range(0,len(chrtids),1000):rows+=wb('POST','/api/v3/stocks/'+str(w['id']),body={'chrtIds':chrtids[start:start+1000]})['stocks']
   mapping={r['chrtId']:r['amount'] for r in rows};assert not set(mapping)-set(chrtids)
   maps[str(w['id'])]=mapping
  except Exception as ex:errors[str(w['id'])]=str(ex)[:200]
 out={'status':'complete','source_key':BASEKEY,'observed_at':now(),'warehouse_response_counts':{k:len(v) for k,v in maps.items()},'requested_chrt_count':len(chrtids),'warehouse_errors':errors,'rows':copy.deepcopy(d['rows']),'summary':d['summary'],'orders_observed_at':d['orders_observed_at'],'physical_stocks_observed_at':{k:v['observed_at'] for k,v in d['physical_stocks'].items()},'wb_writes':0,'moysklad_writes':0,'telegram_calls':0}
 for r in out['rows']:
  ids=[z['sizeID'] for nm in r['current_nm_ids'] if nm in goods for z in goods[nm]['sizes']]
  wh={}
  for w in d['wb_warehouses']:
   mp=maps.get(str(w['id']));wh[str(w['id'])]=sum(mp[x] for x in ids) if mp is not None and ids and all(x in mp for x in ids) else None
  complete=bool(ids) and all(v is not None for v in wh.values());known=sum(v for v in wh.values() if v is not None)
  r.update(wb_by_warehouse=wh,wb_stock_complete=complete,wb_published=known if complete else None,wb_published_known=known,wb_msk_published=wh.get('2126188'),wb_known_positive=any(v is not None and v>0 for v in wh.values()))
  mf,gf=r['msk_free'],r['guangzhou_free']
  if mf is None or gf is None:r['group']='Недостаточно данных об остатках'
  elif mf<=0 and gf<=0:r['group']='Нет физического остатка' if r['msk_stock']<=0 and r['guangzhou_stock']<=0 else 'Остаток занят резервами'
  elif mf<=0 and gf>0:r['group']='Свободный остаток только Гуанджоу'
  elif r['wb_known_positive']:r['group']='Есть доступный остаток МСК и WB'
  elif complete:r['group']='Есть МСК, в WB не опубликован'
  else:r['group']='Есть МСК, остаток WB не подтверждён'
  r['wb_physical_discrepancy']=bool(r['wb_known_positive'] and mf is not None and gf is not None and mf<=0 and gf<=0)
 out['group_summary']=[{'group':group,'products':len(rs),'orders_old':sum(r['orders_old'] for r in rs),'orders_today':sum(r['orders_today'] for r in rs),'lost_orders':sum(r['lost_orders'] for r in rs)} for group in dict.fromkeys(r['group'] for r in out['rows']) for rs in [[r for r in out['rows'] if r['group']==group]]]
 hh=dict(h,Prefer='resolution=ignore-duplicates,return=representation')
 r=s.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=hh,json={'cache_key':KEY,'payload':out,'updated_at':now(),'expires_at':'2027-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status()
 print(json.dumps({k:out[k] for k in ['status','observed_at','warehouse_response_counts','requested_chrt_count','group_summary','wb_writes']},ensure_ascii=False))
if __name__=='__main__':main()
