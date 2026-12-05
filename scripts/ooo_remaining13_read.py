"""One read-only OOO remaining-composition review; no mutation/TG/model APIs."""
import collections,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,stamp,verify_budgets
from ooo_wb_config_cache import statuses
ROOT='ooo_agent:remaining13:2026-12-05:v1'
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':')or key.startswith('ooo_agent:owner_amend:2026-12-05:v1:'):return
  super().allowed(key)
def cohorts(orders,sales,ids):
 latest={};unique={}
 for r in sales:
  if r.get('srid'):
   event=(r.get('date',''),r.get('lastChangeDate',''),str(r.get('saleID','')).startswith('R'))
   latest[r['srid']]=max(latest.get(r['srid'],('','',False)),event)
 for r in orders:
  if r.get('srid')and r.get('lastChangeDate','')>=unique.get(r['srid'],{}).get('lastChangeDate',''):unique[r['srid']]=r
 periods=[('old_mature','2026-10-19','2026-11-14'),('recent_maturing','2026-11-15','2026-11-25'),('recent_unmatured','2026-11-26','2026-12-04'),('last_four_order_days','2026-12-01','2026-12-04'),('combined_recent','2026-11-15','2026-12-04')];out={}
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
 db=DB();a=db.get(ROOT+':request')or{};old=db.get(ROOT+':summary')or{}
 if old.get('status')=='complete'and all((db.get(ROOT+':'+n)or{}).get('status')=='complete'for n in('decision_configuration','decision_budget','decision_funnel')):print('Complete dated read retained; no repeats');return
 if a.get('status')!='approved_read_only'or a.get('cabinet')!='token_1'or len(a.get('nm_ids',[]))!=13 or a.get('telegram_allowed')is not False:raise Stop('Exact read-only authorization required')
 verified=db.get(a['source_execution_key'])or{}
 if verified.get('status')!='verified':raise Stop('Actual post-exclusion readback missing')
 cfg=verified['after'][str(a['cid'])];ids=set(a['nm_ids'])
 if {x['nm_id']for x in cfg['nm_settings']}!=ids or cfg['status']!=11:raise Stop('Verified13-SKU baseline differs')
 wb=os.environ['WB_TOKEN_1'];ex=Executor(db=db,token=wb);ex.identity();deadline=time.time()+130*60
 allowed={('GET','statistics-api.wildberries.ru','/api/v1/supplier/orders'),('GET','statistics-api.wildberries.ru','/api/v1/supplier/sales'),('GET','advert-api.wildberries.ru','/adv/v1/promotion/count'),('GET','advert-api.wildberries.ru','/adv/v3/fullstats'),('POST','advert-api.wildberries.ru','/api/advert/v2/budget'),('GET','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter'),('GET','common-api.wildberries.ru','/api/v1/tariffs/commission')}
 allowed.add(('GET','advert-api.wildberries.ru','/api/advert/v2/adverts'))
 allowed.add(('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products'))
 def read(method,host,path,params=None,body=None):
  if(method,host,path)not in allowed:raise Stop('Read outside endpoint allowlist')
  if method=='POST':
   budget_read=path=='/api/advert/v2/budget'and body=={'advertIds':[a['cid']]}
   funnel_read=path=='/api/analytics/v3/sales-funnel/products'and isinstance(body,dict)and set(body.get('nmIds',[]))==ids and body.get('selectedPeriod')=={'start':'2026-11-21','end':'2026-12-04'}
   if not(budget_read or funnel_read):raise Stop('Only exact budget/funnel READ is allowed')
  key='wb-pause:'+hashlib.sha256((wb+host+path).encode()).hexdigest()
  while time.time()<deadline:
   until=float((db.get(key)or{}).get('until',0))
   if until>time.time():db.put(ROOT+':quota_wait',{'status':'waiting','host':host,'path':path,'until':until,'observed_at':stamp()})
   while time.time()<until:
    if time.time()>deadline:raise Stop('Read window elapsed; keep durable stages')
    time.sleep(min(30,max(.1,until-time.time())))
   r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':wb},timeout=(10,90),allow_redirects=False)
   raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(key,{'until':max(until,time.time()+max(60,delay)+3),'basis':'provider_header'})
   if r.status_code==429:continue
   if r.status_code!=200:raise Stop('Read rejected '+path+' HTTP'+str(r.status_code))
   return r.json()
  raise Stop('Read deadline elapsed')
 def stage(name,fn):
  value=db.get(ROOT+':'+name)or{}
  if value.get('status')=='complete':return value['data']
  value=fn();db.put(ROOT+':'+name,{'status':'complete','observed_at':stamp(),'data':value,'wb_writes':0});return value
 budget=stage('budget',lambda:read('POST','advert-api.wildberries.ru','/api/advert/v2/budget',body={'advertIds':[a['cid']]}));verify_budgets(budget,[a['cid']])
 current=stage('current_statuses',lambda:statuses(read('GET','advert-api.wildberries.ru','/adv/v1/promotion/count')))
 if current.get(str(a['cid']),{}).get('status')!=11:raise Stop('Campaign no longer paused; retain evidence')
 campaign_ids=sorted(set(a['campaign_ids'])|set(map(int,current)))
 all_stats=[]
 for start in range(0,len(campaign_ids),50):
  batch=campaign_ids[start:start+50]
  values=stage('advertising_'+str(start//50),lambda batch=batch:read('GET','advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':','.join(map(str,batch)),'beginDate':'2026-12-02','endDate':'2026-12-04'}))
  if not isinstance(values,list):raise Stop('Advertising response shape invalid')
  all_stats+=values
 if a['cid']not in{r['advertId']for r in all_stats}:raise Stop('Native campaign advertising missing')
 stage('advertising_coverage',lambda:{'requested':campaign_ids,'returned':sorted({r['advertId']for r in all_stats}),'missing_not_zeroed':sorted(set(campaign_ids)-{r['advertId']for r in all_stats})})
 def prices():
  out=[]
  for offset in range(0,5000,1000):
   values=read('GET','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':offset})['data']['listGoods']
   out +=[r for r in values if r['nmID']in ids]
   if len(values)<1000:break
  if {r['nmID']for r in out}!=ids or any(r.get('currencyIsoCode4217')!='RUB'for r in out):raise Stop('Current13 prices incomplete/currency differs')
  return out
 stage('prices',prices)
 stage('commissions',lambda:[x for x in read('GET','common-api.wildberries.ru','/api/v1/tariffs/commission',params={'locale':'ru'}).get('report',[])if x.get('subjectID')==50])
 catalogue=set(a['cabinet_catalogue_ids'])|ids
 def statistics(kind):
  values=read('GET','statistics-api.wildberries.ru','/api/v1/supplier/'+kind,params={'dateFrom':'2026-10-19T00:00:00','flag':0})
  if not isinstance(values,list)or len(values)>=80000:raise Stop('Statistics completeness limit')
  fields=('srid','nmId','supplierArticle','date','lastChangeDate','isCancel')if kind=='orders'else('srid','nmId','supplierArticle','date','lastChangeDate','saleID')
  return [{k:r.get(k)for k in fields}for r in values if r.get('nmId')in catalogue]
 orders=stage('orders',lambda:statistics('orders'));sales=stage('sales',lambda:statistics('sales'));stage('cohorts',lambda:cohorts(orders,sales,ids))
 # Refresh decision-time composition, cash and saleable stocks after a long
 # supplier-history cooldown. Completed historical stages are never recollected.
 def final_configuration():
  values=read('GET','advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':str(a['cid'])})['adverts']
  if len(values)!=1 or values[0]['currency']!='KGS'or {n['nm_id']for n in values[0]['nm_settings']}!=ids:raise Stop('Actual remaining composition changed')
  return values[0]
 stage('decision_configuration',final_configuration)
 value=stage('decision_budget',lambda:read('POST','advert-api.wildberries.ru','/api/advert/v2/budget',body={'advertIds':[a['cid']]}));verify_budgets(value,[a['cid']])
 def final_funnel():
  value=read('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products',body={'selectedPeriod':{'start':'2026-11-21','end':'2026-12-04'},'pastPeriod':{'start':'2026-11-07','end':'2026-11-20'},'nmIds':sorted(ids),'skipDeletedNm':False,'limit':1000,'offset':0})
  rows=value['data']['products']
  if {r['product']['nmId']for r in rows}!=ids:raise Stop('Decision stock/funnel coverage incomplete')
  return value
 stage('decision_funnel',final_funnel)
 db.put(ROOT+':summary',{'status':'complete','finished_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'cid':a['cid'],'nm_ids':sorted(ids),'source_composition_verified_at':verified['verified_at'],'decision_sources_complete':True,'wb_writes':0,'telegram_calls':0,'model_calls':0,'moysklad_writes':0})
 print('Remaining composition fresh read saved privately; zero WB writes/TG/model calls')
if __name__=='__main__':main()

