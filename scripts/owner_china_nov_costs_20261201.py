"""Owner-requested read-only historical inventory-cost snapshots; private outputs only."""
import os,json,time,traceback
from datetime import datetime,timezone,timedelta
from urllib.parse import quote
import requests
ROOT='owner:china_nov_profit:20261201:v1'
def now():return datetime.now(timezone.utc).isoformat()
class IO:
 def __init__(self):
  self.base=os.environ['SUPABASE_URL'].rstrip('/')
  k=os.environ['SUPABASE_SECRET_KEY'];self.h={'apikey':k,'Content-Type':'application/json'}
  if not k.startswith('sb_secret_'):self.h['Authorization']='Bearer '+k
  self.mh={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip'}
 def db(self,k,p=None):
  if p is None:
   r=requests.get(self.base+'/rest/v1/telegram_api_cache',headers=self.h,params={'cache_key':'eq.'+ROOT+':'+k,'select':'payload'},timeout=40);r.raise_for_status();rs=r.json();return rs[0]['payload']if len(rs)==1 else None
  b=dict(cache_key=ROOT+':'+k,payload=p,updated_at=now(),expires_at='2027-12-01T00:00:00Z')
  r=requests.post(self.base+'/rest/v1/telegram_api_cache',headers=self.h|{'Prefer':'resolution=merge-duplicates'},params={'on_conflict':'cache_key'},data=json.dumps(b,ensure_ascii=False).encode(),timeout=60)
  if not r.ok:raise ValueError('Private cache HTTP '+str(r.status_code))
 def ms(self,path,params=None):
  assert path in ['/entity/currency','/entity/store','/entity/product','/entity/variant','/report/stock/all']
  time.sleep(.4);r=requests.get('https://api.moysklad.ru/api/remap/1.2'+path,headers=self.mh,params=params,timeout=60,allow_redirects=False)
  if not r.ok:raise ValueError('MS HTTP '+str(r.status_code)+' '+r.text[:300])
  return r.json()
 def pages(self,path,params=None):
  out=[];offset=0
  while True:
   j=self.ms(path,dict(params or {},limit=1000,offset=offset));part=j['rows'];out.extend(part);offset+=len(part)
   if offset>=j['meta']['size']:break
   assert part and offset<15000
  return out
def main():
 io=IO();scope=io.db('scope');assert scope['status']=='authorized_read_only'
 phase=scope.get('phase','probe');key=phase+'_result'
 if io.db(key):print('Already recorded');return
 io.db('run',dict(status='running',phase=phase,run_id=os.environ.get('GITHUB_RUN_ID'),started_at=now()))
 try:
  if not io.db('catalog'):
   rows=io.pages('/entity/product')+io.pages('/entity/variant')
   catalog=[{k:r[k]for k in ['id','meta','name','code','article','barcodes','product','buyPrice']if k in r}for r in rows]
   io.db('catalog',dict(rows=catalog,observed_at=now()))
  io.db('currencies',dict(rows=io.pages('/entity/currency'),observed_at=now()))
  io.db('stores',dict(rows=io.pages('/entity/store'),observed_at=now()))
  wanted_articles={x['article'].casefold().replace(' ','')for x in scope['items']}
  codes={r['meta']['href'] for r in io.db('catalog')['rows']if r.get('article','').casefold().replace(' ','')in wanted_articles or any(str(v)in {b for x in scope['items']for b in x['barcodes']}for d in r.get('barcodes',[])for v in d.values())}
  assert codes
  dates=scope['dates']if phase=='full' else [scope['dates'][0],'2026-11-02','2026-11-29']
  def read_date(dt):
   if io.db('historical:'+dt):return
   params=dict(filter='moment='+dt+' 23:59:59;stockMode=all;quantityMode=all')
   rows=io.pages('/report/stock/all',params)
   matched=[r for r in rows if r.get('meta',{}).get('href')in codes or r.get('article','').casefold().replace(' ','')in wanted_articles]
   io.db('historical:'+dt,dict(date=dt,requested_parameters=params,total_rows=len(rows),rows=[{k:r[k]for k in ['meta','code','name','article','stock','price','sumTotal']if k in r}for r in matched],observed_at=now(),note='Historical stock-average cost, not per-sale FIFO batch identification'))
  from concurrent.futures import ThreadPoolExecutor
  with ThreadPoolExecutor(max_workers=3)as pool:list(pool.map(read_date,dates))
  io.db(key,dict(status='complete',dates=dates,matched_products=len(codes),observed_at=now(),ms_writes=0,wb_writes=0))
  print('Historical read completed; dates',len(dates))
 except Exception as e:
  io.db(key,dict(status='failed',exception=type(e).__name__,reason=str(e)[:350],observed_at=now()))
  print('Historical read failed; see private receipt');raise SystemExit(1)
if __name__=='__main__':main()
