"""Dated OOO read-only supplier cohort refresh; zero mutation and message endpoints."""
import collections,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,stamp
ROOT='ooo_agent:review_cohorts:2026-12-07:v1'
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':'):return
  super().allowed(key)
def cohorts(orders,sales,ids):
 latest={};unique={}
 for r in sales:
  if r.get('srid'):
   event=(r.get('date',''),r.get('lastChangeDate',''),str(r.get('saleID','')).startswith('R'))
   latest[r['srid']]=max(latest.get(r['srid'],('','',False)),event)
 for r in orders:
  if r.get('srid')and r.get('lastChangeDate','')>=unique.get(r['srid'],{}).get('lastChangeDate',''):unique[r['srid']]=r
 periods=[('old_mature','2026-10-19','2026-11-14'),('recent_maturing','2026-11-15','2026-11-25'),('recent_unmatured','2026-11-26','2026-12-06'),('last_four_order_days','2026-12-03','2026-12-06'),('combined_recent','2026-11-15','2026-12-06')];out={}
 for name,start,end in periods:
  vals={n:collections.Counter()for n in ids}
  for srid,r in unique.items():
   if r.get('nmId')not in ids or not start<=r.get('date','')[:10]<=end:continue
   v=vals[r['nmId']];v['ordered']+=1
   if srid in latest:v['returned'if latest[srid][2]else'paid']+=1;v['closed']+=1
   elif r.get('isCancel'):v['cancelled']+=1;v['closed']+=1
   else:v['unresolved']+=1
  out[name]={'from':start,'to':end,'rows':[{'nm':n,**dict(v)}for n,v in vals.items()]}
 return out
def main():
 db=DB();a=db.get(ROOT+':request')or{}
 if a.get('status')!='approved_read_only'or a.get('cabinet')!='token_1'or a.get('telegram_allowed')is not False:raise Stop('Read-only request required')
 if (db.get(ROOT+':summary')or{}).get('status')=='complete':print('Complete dated cohort read retained');return
 ids=set(a['nm_ids']);token=os.environ['WB_TOKEN_1'];Executor(db=db,token=token).identity();deadline=time.time()+85*60
 def stage(kind):
  old=db.get(ROOT+':'+kind)or{}
  if old.get('status')=='complete':return old['data']
  host='statistics-api.wildberries.ru';path='/api/v1/supplier/'+kind;key='wb-pause:'+hashlib.sha256((token+host+path).encode()).hexdigest()
  while time.time()<deadline:
   until=float((db.get(key)or{}).get('until',0))
   if until>time.time():db.put(ROOT+':quota_wait',{'until':until,'path':path,'observed_at':stamp()})
   while time.time()<until:
    if time.time()>deadline:raise Stop('Read window elapsed; retain stages')
    time.sleep(min(30,max(.1,until-time.time())))
   r=requests.get('https://'+host+path,params={'dateFrom':'2026-10-19T00:00:00','flag':0},headers={'Authorization':token},timeout=(10,90),allow_redirects=False)
   raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(key,{'until':max(until,time.time()+max(60,delay)+3),'basis':'provider_header'})
   if r.status_code==429:continue
   if r.status_code!=200:raise Stop('Supplier read rejected HTTP'+str(r.status_code))
   rows=r.json()
   if not isinstance(rows,list)or len(rows)>=80000:raise Stop('Incomplete supplier history')
   fields=('srid','nmId','supplierArticle','date','lastChangeDate','isCancel')if kind=='orders'else('srid','nmId','supplierArticle','date','lastChangeDate','saleID')
   rows=[{k:x.get(k)for k in fields}for x in rows if x.get('nmId')in ids];db.put(ROOT+':'+kind,{'status':'complete','observed_at':stamp(),'data':rows,'wb_writes':0});return rows
  raise Stop('Read window elapsed')
 orders=stage('orders');sales=stage('sales');value=cohorts(orders,sales,ids)
 db.put(ROOT+':cohorts',{'status':'complete','observed_at':stamp(),'data':value,'wb_writes':0})
 db.put(ROOT+':summary',{'status':'complete','finished_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'wb_writes':0,'telegram_calls':0,'model_calls':0,'catalogue':len(ids)})
 print('Fresh matched cohorts saved privately; zero WB writes/TG/model calls')
if __name__=='__main__':main()

