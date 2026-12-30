"""Read-only Monday orders comparison and current WB/MSK/Guangzhou availability."""
import os,json,time,copy
from collections import Counter
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import requests
from china_hourly_sales_read import read_orders,select_rows
from china_moysklad_read import Reader
ROOT='china_agent:owner_monday_stock_compare:2026-11-30:v1'
MSK=ZoneInfo('Europe/Moscow');CUT=datetime(2026,11,30,22,tzinfo=MSK);OLDCUT=datetime(2026,11,23,22,tzinfo=MSK)
def now():return datetime.now(timezone.utc).isoformat()
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 session=requests.Session();base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];h={'apikey':sec,**({} if (sec).startswith("sb_secret_") else {"Authorization": "Bearer " + (sec)})}
 def dbget(key):
  r=session.get(base+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();rs=r.json();return rs[0]['payload'] if rs else None
 def save(key,value):
  hh=dict(h,Prefer='resolution=ignore-duplicates,return=representation')
  r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=hh,json={'cache_key':key,'payload':value,'updated_at':now(),'expires_at':'2027-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status()
 if dbget(ROOT):print('Complete saved comparison exists; no repeated reads');return
 delay=(CUT-datetime.now(timezone.utc).astimezone(MSK)).total_seconds()
 if delay>0:
  assert delay<150,'Cutoff too far in future'
  while delay>0:time.sleep(min(20,delay));delay=(CUT-datetime.now(timezone.utc).astimezone(MSK)).total_seconds()
 calls=[]
 def wb(method,path,params=None,body=None,host='marketplace-api.wildberries.ru'):
  allowed=(method=='GET' and host=='marketplace-api.wildberries.ru' and path in ['/api/v3/orders','/api/v3/warehouses']) or(method=='POST' and host=='marketplace-api.wildberries.ru' and path.startswith('/api/v3/stocks/')) or(method=='GET' and host=='discounts-prices-api.wildberries.ru' and path=='/api/v2/list/goods/filter')
  assert allowed
  for i in range(4):
   calls.append({'method':method,'host':host,'path':path,'at':now()})
   r=session.request(method,'https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},params=params,json=body,timeout=(10,55))
   if r.status_code==429 and i<3:time.sleep(15);continue
   if not r.ok:raise RuntimeError(path+' HTTP '+str(r.status_code))
   return r.json()
 core=dbget(ROOT+':orders')
 if core:oldrows=core['old_orders'];newrows=core['today_orders'];out=dict(core)
 else:
  past=dbget('china_agent:hourly_sales_api:v1:snapshot:2026-11-23T23:MSK')
  assert past and past['orders']['0']['status']=='complete'
  oldrows=select_rows(past['orders']['0']['rows'],datetime(2026,11,23,tzinfo=MSK),OLDCUT)
  cached=dbget('china_agent:hourly_sales_api:v1:snapshot:2026-11-30T22:MSK')
  if cached and cached.get('orders',{}).get('0',{}).get('status')=='complete':
   newrows=select_rows(cached['orders']['0']['rows'],datetime(2026,11,30,tzinfo=MSK),CUT);newsource='china_agent:hourly_sales_api:v1:snapshot:2026-11-30T22:MSK'
  else:
   raw=read_orders(lambda p,ps:wb('GET',p,ps),datetime(2026,11,30,tzinfo=MSK),CUT)
   newrows=select_rows(list(raw.values()),datetime(2026,11,30,tzinfo=MSK),CUT);newsource='fresh_bounded_FBS_read'
  out={'status':'orders_complete','cabinet':'token_3','period_old':'2026-11-23','period_today':'2026-11-30','cutoff_time_msk':'22:00:00','old_source':'china_agent:hourly_sales_api:v1:snapshot:2026-11-23T23:MSK','today_source':newsource,'old_orders':oldrows,'today_orders':newrows,'orders_observed_at':now(),'wb_writes':0,'moysklad_writes':0,'telegram_calls':0}
  save(ROOT+':orders',out)
 old=Counter(str(o['article']).casefold() for o in oldrows);new=Counter(str(o['article']).casefold() for o in newrows)
 declining=sorted([a for a,n in old.items() if new[a]<n],key=lambda a:(new[a]-old[a],-old[a],a))
 names={str(o['article']).casefold():o['article'] for o in oldrows+newrows}
 articles=[names[k] for k in declining];assert articles
 out['declining_articles']=articles
 allgoods=[];offset=0
 while True:
  part=wb('GET','/api/v2/list/goods/filter',{'limit':1000,'offset':offset},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];allgoods.extend(part)
  if len(part)<1000:break
  offset+=1000
 out['catalogue_observed_at']=now()
 current={a:[g for g in allgoods if g['vendorCode'].casefold()==a] for a in declining}
 goods=[g for gs in current.values() for g in gs]
 chrtids=sorted({s['sizeID'] for g in goods for s in g['sizes']})
 warehouses=wb('GET','/api/v3/warehouses');assert isinstance(warehouses,list)
 whs=[w for w in warehouses if not w.get('isDeleting',False) and not w.get('isProcessing',False)]
 out['wb_warehouses']=[{k:w.get(k) for k in ['id','name','officeId','cargoType']} for w in whs];stocks={};errors={}
 for w in whs:
  try:
   rows=[]
   for start in range(0,len(chrtids),1000):
    response=wb('POST','/api/v3/stocks/'+str(w['id']),body={'chrtIds':chrtids[start:start+1000]});rows+=response['stocks']
   mapping={r['chrtId']:r['amount'] for r in rows};assert set(mapping)==set(chrtids),'WB stock response coverage incomplete'
   stocks[str(w['id'])]=mapping
  except Exception as ex:errors[str(w['id'])]=str(ex)[:200]
 out['wb_stock_observed_at']=now();out['wb_stock_errors']=errors
 class CachedReader(Reader):
  def __init__(self):super().__init__();self.page_cache={}
  def pages(self,path,params):
   if path not in ['/entity/store','/entity/product']:return super().pages(path,params)
   key=(path,json.dumps(params,sort_keys=True))
   if key not in self.page_cache:self.page_cache[key]=super().pages(path,params)
   return copy.deepcopy(self.page_cache[key])
 reader=CachedReader();physical={}
 for role in ['msk','guangzhou']:
  try:physical[role]=reader.stock(articles,role)
  except Exception as ex:physical[role]={'coverage_complete':False,'rows':[],'error':str(ex)[:200],'observed_at':now()}
 out['physical_stocks']=physical
 maps={role:{str(r['article']).casefold():r for r in info['rows']} for role,info in physical.items()}
 result=[]
 for a in declining:
  gs=current[a];m=maps['msk'].get(a);g=maps['guangzhou'].get(a)
  perwh={}
  for wh,mp in stocks.items():perwh[wh]=sum(mp[s['sizeID']] for gg in gs for s in gg['sizes']) if gs else None
  complete=bool(gs) and bool(whs) and not errors
  pub=sum(perwh.values()) if complete else None
  mf=m['stock']-m['reserve'] if m and m.get('stock') is not None and m.get('reserve') is not None else None
  gf=g['stock']-g['reserve'] if g and g.get('stock') is not None and g.get('reserve') is not None else None
  if mf is None or gf is None:group='Недостаточно данных об остатках'
  elif mf<=0 and gf<=0:
   group='Нет физического остатка' if m['stock']<=0 and g['stock']<=0 else 'Остаток занят резервами'
  elif mf<=0 and gf>0:group='Свободный остаток только Гуанджоу'
  elif pub is None:group='Есть МСК, остаток WB не подтверждён'
  elif pub<=0:group='Есть МСК, в WB не опубликован'
  else:group='Есть доступный остаток МСК и WB'
  oldnms=sorted({o['nmId'] for o in oldrows if str(o['article']).casefold()==a});newnms=sorted({o['nmId'] for o in newrows if str(o['article']).casefold()==a});currentnms=sorted(g['nmID'] for g in gs)
  result.append({'article':names[a],'orders_old':old[a],'orders_today':new[a],'lost_orders':old[a]-new[a],'change_pct':(new[a]/old[a]-1)*100,'msk_stock':m.get('stock') if m else None,'msk_reserve':m.get('reserve') if m else None,'msk_free':mf,'guangzhou_stock':g.get('stock') if g else None,'guangzhou_reserve':g.get('reserve') if g else None,'guangzhou_free':gf,'wb_published':pub,'wb_stock_complete':complete,'wb_by_warehouse':perwh,'group':group,'old_nm_ids':oldnms,'today_nm_ids':newnms,'current_nm_ids':currentnms,'identity_note':'Набор nmID изменился; сравнение по точному артикулу' if newnms and set(oldnms)!=set(newnms) else None,'wb_physical_discrepancy':bool(pub and mf is not None and gf is not None and mf<=0 and gf<=0)})
 out['rows']=result;out['group_summary']=[{'group':group,'products':len(rs),'orders_old':sum(r['orders_old'] for r in rs),'orders_today':sum(r['orders_today'] for r in rs),'lost_orders':sum(r['lost_orders'] for r in rs)} for group in dict.fromkeys(r['group'] for r in result) for rs in [[r for r in result if r['group']==group]]]
 out['summary']={'orders_old':len(oldrows),'orders_today':len(newrows),'declining_products':len(result),'decliners_orders_old':sum(r['orders_old'] for r in result),'decliners_orders_today':sum(r['orders_today'] for r in result),'gross_lost_orders':sum(r['lost_orders'] for r in result),'other_products_offset':len(newrows)-len(oldrows)+sum(r['lost_orders'] for r in result),'zero_price_orders_old':sum(bool(o.get('isZeroOrder')) for o in oldrows),'zero_price_orders_today':sum(bool(o.get('isZeroOrder')) for o in newrows)}
 out.update(status='complete',completed_at=now(),calls=calls,method='Unique FBS order IDs grouped by exact casefolded seller article; both Mondays00:00-22:00MSK. PublishedWBsum across configured seller warehouses is availability quantity, not independent physical units. MoySkladfree=stock-reserve; missing remainsnull. Stock snapshot now, not historical proof stocks caused decline.')
 save(ROOT,out);print(json.dumps({'status':'complete','summary':out['summary'],'groups':out['group_summary'],'completed_at':out['completed_at'],'wb_writes':0,'moysklad_writes':0,'telegram_calls':0},ensure_ascii=False))
if __name__=='__main__':main()
