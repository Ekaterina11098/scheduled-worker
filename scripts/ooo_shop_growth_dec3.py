"""Whole OOO assortment evidence, resumable stages. Read-only WB/MSK; no Telegram/model credentials."""
import collections,datetime,hashlib,json,os,time,requests,re
from ooo_report_executor import DB as BaseDB,Executor,Stop,stamp,verify_budgets
from ooo_wb_config_cache import statuses,reusable,remember
from moysklad_warehouses import select_store
ROOT='ooo_agent:shop_growth:2026-12-03:v1'
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':'):return
  super().allowed(key)
def summarize(orders,sales,ids):
 latest={};unique={}
 for r in sales:
  if r.get('srid'):
   event=(r.get('lastChangeDate',''),r.get('date',''),str(r.get('saleID','')).startswith('R'))
   if event>=latest.get(r['srid'],('','','')):latest[r['srid']]=event
 for r in orders:
  if r.get('srid')and r.get('lastChangeDate','')>=unique.get(r['srid'],{}).get('lastChangeDate',''):unique[r['srid']]=r
 out={}
 periods=[('old_mature','2026-10-19','2026-11-14'),('recent_maturing','2026-11-15','2026-11-25'),('recent_unmatured','2026-11-26','2026-12-02'),('last_four_order_days','2026-11-29','2026-12-02'),('combined_recent','2026-11-15','2026-12-02')]
 for name,start,end in periods:
  vals={nm:collections.Counter()for nm in ids}
  for srid,r in unique.items():
   if not start<=r.get('date','')[:10]<=end:continue
   v=vals[r['nmId']];v['ordered']+=1
   if srid in latest:v['returned'if latest[srid][2]else'paid']+=1;v['closed']+=1
   elif r.get('isCancel'):v['cancelled']+=1;v['closed']+=1
   else:v['unresolved']+=1
  out[name]={'from':start,'to':end,'rows':[{'nm':nm,**dict(v)}for nm,v in vals.items()]}
 daily={}
 for r in unique.values():
  day=r.get('date','')[:10]
  if '2026-11-15'<=day<='2026-12-02':
   v=daily.setdefault(day,collections.Counter());v['orders']+=1;v['cancelled']+=bool(r.get('isCancel'))
 return out,{k:dict(v)for k,v in sorted(daily.items())}
def main():
 db=DB();request=db.get(ROOT+':request')or{};base=db.get(ROOT+':baseline')or{}
 if request.get('status')!='approved_read_only'or request.get('cabinet')!='token_1'or len(base.get('catalogue',[]))!=351:raise Stop('Full owner review authorization missing')
 if(db.get(ROOT+':summary')or{}).get('status')=='complete':print('Complete all-assortment evidence reused; no duplicate collector');return
 wb=os.environ['WB_TOKEN_1'];ex=Executor(db=db,token=wb);ex.identity();deadline=time.time()+14400
 allowed={('POST','content-api.wildberries.ru','/content/v2/get/cards/list'),('POST','content-api.wildberries.ru','/content/v2/get/cards/trash'),('GET','statistics-api.wildberries.ru','/api/v1/supplier/orders'),('GET','statistics-api.wildberries.ru','/api/v1/supplier/sales'),('GET','common-api.wildberries.ru','/api/v1/tariffs/commission'),('GET','advert-api.wildberries.ru','/adv/v1/promotion/count'),('GET','advert-api.wildberries.ru','/api/advert/v2/adverts'),('POST','advert-api.wildberries.ru','/api/advert/v2/budget')}
 allowed.add(('GET','advert-api.wildberries.ru','/adv/v3/fullstats'))
 def read(method,host,path,params=None,body=None):
  if(method,host,path)not in allowed:raise Stop('Read endpoint outside explicit scope')
  pause='wb-pause:'+hashlib.sha256((wb+host+path).encode()).hexdigest()
  while time.time()<deadline:
   until=float((db.get(pause)or{}).get('until',0))
   if time.time()<until:db.put(ROOT+':quota_wait',{'status':'waiting','host':host,'path':path,'until':until,'observed_at':stamp()})
   while time.time()<until:
    if time.time()>deadline:raise Stop('Provider quota exceeds read deadline')
    time.sleep(min(30,until-time.time()+.1))
   r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':wb},timeout=(10,90),allow_redirects=False)
   raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(pause,{'until':max(until,time.time()+max(delay,60)+3),'basis':'provider_header'})
   if r.status_code==429:continue
   if r.status_code!=200:raise Stop('Read rejected '+path+' HTTP'+str(r.status_code))
   return r.json()
  raise Stop('Read deadline elapsed')
 def stage(name,fn):
  key=ROOT+':'+name;old=db.get(key)or{}
  if old.get('status')=='complete':return old['data']
  value=fn();db.put(key,{'status':'complete','observed_at':stamp(),'data':value,'wb_writes':0});return value
 def cards(trash=False):
  rows=[];cursor={'limit':100};path='/content/v2/get/cards/'+('trash'if trash else'list');seen=set()
  for page in range(20):
   settings={'sort':{'ascending':True},'cursor':cursor}
   if not trash:settings['filter']={'withPhoto':-1}
   v=read('POST','content-api.wildberries.ru',path,body={'settings':settings});part=v.get('cards',[])
   rows += [{k:c.get(k)for k in('nmID','vendorCode','subjectID','subjectName','title','createdAt','updatedAt','trashedAt','dimensions')}|{'photos_count':len(c.get('photos',[]))}for c in part]
   cur=v.get('cursor',{})
   if cur.get('total',len(part))<100:return rows
   marker='trashedAt'if trash else'updatedAt';pair=(cur.get(marker),cur.get('nmID'))
   if None in pair or pair in seen:raise Stop('Card pagination completeness failed')
   seen.add(pair);cursor={'limit':100,marker:pair[0],'nmID':pair[1]}
  raise Stop('Card pagination bound')
 live=stage('cards_live',lambda:cards());trash=stage('cards_trash',lambda:cards(True));ids={r['nm']for r in base['catalogue']}|{r['nmID']for r in live}|{r['nmID']for r in trash}
 def statistics(kind):
  v=read('GET','statistics-api.wildberries.ru','/api/v1/supplier/'+kind,params={'dateFrom':'2026-10-19T00:00:00','flag':0})
  if not isinstance(v,list)or len(v)>=80000:raise Stop('Statistics pagination/completeness limit')
  fields=('srid','nmId','supplierArticle','date','lastChangeDate','isCancel')if kind=='orders'else('srid','nmId','supplierArticle','date','lastChangeDate','saleID')
  return [{k:r.get(k)for k in fields}for r in v if r.get('nmId')in ids]
 orders=stage('orders',lambda:statistics('orders'));sales=stage('sales',lambda:statistics('sales'));cohorts,daily=summarize(orders,sales,ids)
 stage('cohorts',lambda:cohorts)
 subjects={r.get('subjectID')for r in live if r.get('subjectID')};comm=stage('commissions',lambda:[r for r in read('GET','common-api.wildberries.ru','/api/v1/tariffs/commission',params={'locale':'ru'}).get('report',[])if r.get('subjectID')in subjects])
 counts=stage('current_statuses',lambda:statuses(read('GET','advert-api.wildberries.ru','/adv/v1/promotion/count')))
 current_ids=sorted(int(k)for k,v in counts.items()if v['status']in(9,11));configs={};missing=[]
 for cid in current_ids:
  entry=db.get('ooo_agent:wb_configs:v1:token_1:'+str(cid))
  if reusable(entry,counts[str(cid)]):configs[str(cid)]=entry['configuration']
  else:missing.append(cid)
 if missing:
  rows=stage('changed_configs',lambda:read('GET','advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,missing))})['adverts'])
  if {c['id']for c in rows}!=set(missing):raise Stop('Configuration coverage incomplete')
  remember(db,rows);configs.update({str(c['id']):c for c in rows})
 budgets=stage('budgets',lambda:read('POST','advert-api.wildberries.ru','/api/advert/v2/budget',body={'advertIds':current_ids}));verify_budgets(budgets,current_ids)
 # One deliberate refresh after the morning extract: late attribution can
 # change exclusion decisions. Reuse this stage on every subsequent resume.
 stage('post_change_advertising',lambda:read('GET','advert-api.wildberries.ru','/adv/v3/fullstats',params={'ids':','.join(map(str,current_ids)),'beginDate':'2026-12-01','endDate':'2026-12-02'}))
 # Resolve only genuinely missing purchase costs for serving items with buyouts
 # or current campaign membership. Reuse all dated complete MSK stock costs.
 candidates=[];co={name:{r['nm']:r for r in c['rows']}for name,c in cohorts.items()};liveids={r['nmID']for r in live}
 for r in base['catalogue']:
  n=r['nm'];stock=r.get('wb_stock')or{};cost=r.get('msk')or{}
  need=(stock.get('wb',0)>0 or stock.get('mp',0)>0)and not(cost.get('stock',0)>0 and cost.get('price',0)>0)and str(n)not in base.get('known_costs',{})and(co['combined_recent'][n].get('paid',0)>0 or r.get('memberships'))
  if n in liveids and need:candidates.append(r)
 if len(candidates)>30:raise Stop('Unexpected missing-cost coverage; retain evidence')
 if candidates:
  token=os.environ['MOYSKLAD_API_TOKEN'];mcache={};url='https://api.moysklad.ru/api/remap/1.2'
  def get(path,params=None):
   if not(path in('/entity/store','/entity/product','/entity/supply','/entity/enter')or re.fullmatch(r'/entity/(supply|enter)/[0-9a-f-]{36}/positions',path)):raise Stop('MSK read scope')
   key=path+json.dumps(params or{},sort_keys=True)
   if key in mcache:return mcache[key]
   for attempt in range(3):
    q=requests.get(url+path,params=params,headers={'Authorization':'Bearer '+token,'Accept-Encoding':'gzip'},timeout=(10,60),allow_redirects=False)
    if q.status_code==429 or q.status_code>=500:
     if attempt==2:raise Stop('MSK read quota/error')
     wait=max(2,float(q.headers.get('Retry-After')or 2))
     while wait>0:part=min(30,wait);time.sleep(part);wait-=part
     continue
    if q.status_code!=200:raise Stop('MSK read rejected')
    mcache[key]=q.json();return mcache[key]
  store=select_store(get('/entity/store',{'limit':1000})['rows'],'msk')
  for r in candidates:
   key=ROOT+':cost:'+str(r['nm'])
   if(db.get(key)or{}).get('status')=='complete':continue
   rows=get('/entity/product',{'filter':'article='+r['article'],'limit':1000})['rows'];ps=[p for p in rows if p.get('article')==r['article']]
   if len(ps)!=1:raise Stop('Exact MSK product missing')
   p=ps[0];docs=[]
   for kind in ('supply','enter'):
    values=get('/entity/'+kind,{'filter':'assortment='+p['meta']['href']+';store='+store['meta']['href']+';applicable=true','order':'moment,desc','limit':2,'expand':'rate.currency'})['rows']
    for d in values:
     matches=[];offset=0
     while True:
      v=get('/entity/'+kind+'/'+d['id']+'/positions',{'limit':1000,'offset':offset});offset+=len(v['rows'])
      matches += [{k:x.get(k)for k in('quantity','price','discount','overhead','cost')}for x in v['rows']if x.get('assortment',{}).get('meta',{}).get('href')==p['meta']['href']]
      if offset==v['meta']['size']:break
      if not v['rows']or offset>5000:raise Stop('MSK positions incomplete')
     docs.append({'kind':kind,'id':d['id'],'moment':d['moment'],'rate':d.get('rate'),'positions':matches})
    if docs:break
   db.put(key,{'status':'complete','nm':r['nm'],'article':r['article'],'documents':docs,'observed_at':stamp(),'moysklad_writes':0})
 db.put(ROOT+':summary',{'status':'complete','finished_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'historical_ids':len(base['catalogue']),'live_cards':len(live),'trash_cards':len(trash),'cohort_ids':len(ids),'missing_cost_checked':[r['nm']for r in candidates],'daily_orders':daily,'current_configurations':configs,'wb_writes':0,'moysklad_writes':0,'telegram_calls':0,'model_calls':0})
 print('Whole OOO catalogue evidence saved privately; no provider mutations or Telegram')
if __name__=='__main__':main()