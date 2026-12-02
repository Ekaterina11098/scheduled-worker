"""One read-only owner-requested sales/ad snapshot. No Telegram/model/WB writes."""
import datetime,hashlib,json,os,time,requests,email.utils
from ooo_report_executor import DB as BaseDB,Executor,Stop,stamp,verify_budgets
ROOT='ooo_agent:review:2026-12-02:owner:v1'
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':'):return
  super().allowed(key)
def run():
 db=DB();auth=db.get(ROOT+':request')or{}
 if auth.get('status')!='approved_read_only'or auth.get('cabinet')!='token_1'or auth.get('ids')!=[39605581,40385586,42139012,42217183,42217557]:raise Stop('Exact read request missing')
 old=db.get(ROOT+':summary')or{}
 if old.get('status')=='complete':print('Complete saved snapshot reused; no duplicate reads');return
 token=os.environ['WB_TOKEN_1'];Executor(db=db,token=token).identity();deadline=time.time()+1800
 def read(name,host,method,path,params=None,body=None):
  key=ROOT+':'+name;cached=db.get(key)or{}
  if cached.get('status')=='complete':return cached['data']
  pause='wb-pause:'+hashlib.sha256((token+host+path).encode()).hexdigest()
  while time.time()<deadline:
   until=float((db.get(pause)or{}).get('until',0))
   while time.time()<until:
    if time.time()>deadline:raise Stop('Quota window exceeds read deadline')
    time.sleep(min(30,until-time.time()+.1))
   r=requests.request(method,'https://'+host+path,headers={'Authorization':token},params=params,json=body,timeout=(10,60),allow_redirects=False)
   raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset');delay=0
   if raw:
    try:delay=float(raw)
    except ValueError:
     try:delay=email.utils.parsedate_to_datetime(raw).timestamp()-time.time()
     except (ValueError,TypeError):delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(pause,{'until':max(until,time.time()+max(delay,60)+3),'basis':'provider_header'})
   if r.status_code==429:continue
   if r.status_code!=200:
    db.put(key,{'status':'rejected','http_status':r.status_code,'observed_at':stamp()});raise Stop('Read rejected '+name+' HTTP'+str(r.status_code))
   value=r.json();db.put(key,{'status':'complete','observed_at':stamp(),'data':value,'wb_writes':0});return value
  raise Stop('Read deadline elapsed')
 ids=auth['ids'];ads=read('advertising','advert-api.wildberries.ru','GET','/adv/v3/fullstats',{'ids':','.join(map(str,ids)),'beginDate':'2026-12-02','endDate':'2026-12-02'})
 budgets=read('budgets','advert-api.wildberries.ru','POST','/api/advert/v2/budget',body={'advertIds':ids});verify_budgets(budgets,ids)
 orders=read('orders','statistics-api.wildberries.ru','GET','/api/v1/supplier/orders',{'dateFrom':'2026-12-01T00:00:00','flag':0})
 sales=read('sales','statistics-api.wildberries.ru','GET','/api/v1/supplier/sales',{'dateFrom':'2026-12-01T00:00:00','flag':0})
 db.put(ROOT+':summary',{'status':'complete','finished_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'stage_keys':[ROOT+':'+n for n in ('advertising','budgets','orders','sales')],'wb_writes':0,'telegram_calls':0,'model_calls':0})
 print('Read-only current ad/budget/order/sale snapshot completed; private data only')
if __name__=='__main__':run()
