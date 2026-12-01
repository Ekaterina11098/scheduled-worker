"""Read exact November FBS history once; retain only17 incoming fur items and derive dates."""
import os,json,time
from datetime import datetime,timezone,timedelta
from collections import Counter
import requests
from china_cloud_cost_control import Cache,stamp
KEY='china_agent:owner_fur17:2026-12-01:v1:orders_nov'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache()
 if c.get(KEY):print('Saved history reused; no repeated reads');return
 ids={r['nm_id']for r in c.get('china_agent:owner_fur17:2026-12-01:v1:request')['scope']};tz=timezone(timedelta(hours=3));first=datetime(2026,11,1,tzinfo=tz);end=datetime(2026,12,1,tzinfo=tz);cursor=0;seen=set();rows=[];pages=0;total=0
 e=dict(status='reading',period_from='2026-11-01',period_to='2026-11-30',wb_writes=0,telegram_calls=0);assert c.create(KEY,e)
 try:
  for _ in range(20):
   time.sleep(1)
   r=requests.get('https://marketplace-api.wildberries.ru/api/v3/orders',headers={'Authorization':os.environ['WB_TOKEN_3']},params={'dateFrom':int(first.timestamp()),'dateTo':int(end.timestamp()),'limit':1000,'next':cursor},timeout=(10,50));assert r.ok,'WB history HTTP '+str(r.status_code);j=r.json();part=j['orders'];pages+=1;total+=len(part)
   for z in part:
    if z['id']in seen:raise ValueError('Duplicate history identity')
    seen.add(z['id'])
    if z.get('nmId')in ids:rows.append({k:z.get(k)for k in('id','nmId','article','createdAt','warehouseId')})
   next_cursor=j.get('next',0)
   if not part or len(part)<1000 or not next_cursor:break
   assert next_cursor!=cursor;cursor=next_cursor
  else:raise ValueError('History coverage bound')
  result=[]
  for nm in sorted(ids):
   rr=[z for z in rows if z['nmId']==nm];days=Counter(datetime.fromisoformat(z['createdAt'].replace('Z','+00:00')).astimezone(tz).date().isoformat()for z in rr);result.append(dict(nm_id=nm,created_orders=len(rr),last_order_day=max(days)if days else None,daily=dict(sorted(days.items()))))
  e.update(status='complete',observed_at=stamp(),pages=pages,total_history_rows=total,retained_rows=len(rows),rows=result,basis='WB FBS created units, all statuses, deduplicated order ID; not buyouts')
 except Exception as ex:e.update(status='partial',reason=str(ex)[:180]if isinstance(ex,(ValueError,RuntimeError,AssertionError))else type(ex).__name__,pages=pages)
 c.put(KEY,e);print(json.dumps({k:e[k]for k in('status','pages','wb_writes','telegram_calls')}))
if __name__=='__main__':main()

