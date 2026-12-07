"""Continue saved one-item MSK audit using documented finance report-ID reads."""
import os,time,json,hashlib,requests
from china_codex_cloud import DB,stamp
from ooo_report_executor import Executor
ROOT='ooo_agent:arenas80_audit:2026-12-07:v1'
FIELDS=['rrdId','reportId','nmId','vendorCode','currency','docTypeName','sellerOperName','quantity','retailPrice','retailPriceWithDisc','retailAmount','commissionPercent','kvwBase','kvw','forPay','ppvzSalesCommission','vw','vwNds','acquiringFee','acquiringPercent','paymentProcessing','deliveryAmount','returnAmount','deliveryService','rebillLogisticCost','paidStorage','deduction','paidAcceptance','penalty','additionalPayment','cashbackAmount','cashbackDiscount','cashbackCommissionChange','installmentCofinancingAmount','deliveryMethod','saleDt','orderDt','rrDate','srid','officeName','spp','reportType']
def main():
 db=DB();a=db.get(ROOT+':request')or{};old=db.get(ROOT+':evidence')or{}
 if a.get('status')!='approved_read_only'or a.get('cabinet')!='token_1'or a.get('telegram_allowed')is not False or len(a.get('products',[]))!=1:raise RuntimeError('Exact read authorization required')
 if not old.get('documents')or not old.get('stock_rows')or not old.get('commission'):raise RuntimeError('Saved exact MSK cost/commission evidence required; never recollect')
 wanted={str(x['nm'])for x in a['products']};wb=os.environ['WB_TOKEN_1']
 # DB for identity validation uses the standard existing token_1 safeguards.
 from ooo_report_executor import DB as EDB
 Executor(db=EDB(),token=wb).identity()
 key=ROOT+':finance_by_id';s=db.get(key)or{'status':'reading','reports':{},'started_at':stamp(),'wb_writes':0,'telegram_calls':0,'model_calls':0};deadline=time.time()+85*60
 if s.get('status')=='complete':print('Complete report-ID audit retained');return
 def save():db.update(key,s)if db.get(key)else db.once(key,s)
 save()
 def read(path,body):
  if path!='/api/finance/v1/sales-reports/list'and not(path.startswith('/api/finance/v1/sales-reports/detailed/')and path.rsplit('/',1)[1].isdigit()):raise RuntimeError('Read endpoint outside allowlist')
  host='finance-api.wildberries.ru';pause='wb-pause:'+hashlib.sha256((wb+host+path).encode()).hexdigest()
  while time.time()<deadline:
   until=float((db.get(pause)or{}).get('until',0))
   if until>time.time():s['waiting']={'path':path,'until':until};save()
   while time.time()<until:
    if time.time()>deadline:raise RuntimeError('Read deadline; durable pages retained')
    time.sleep(min(30,max(.1,until-time.time())))
   r=requests.post('https://'+host+path,json=body,headers={'Authorization':wb},timeout=(10,180),allow_redirects=False)
   raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):
    value={'until':max(until,time.time()+max(60,delay)+3),'basis':'provider_header'};db.update(pause,value)if db.get(pause)else db.once(pause,value)
   if r.status_code==429:continue
   s.setdefault('http',[]).append({'path':path,'http_status':r.status_code,'observed_at':stamp()});save()
   if r.status_code==204:return None
   if r.status_code!=200:s.update(status='unavailable',http_status=r.status_code,error=r.text[:1000]);save();return False
   value={'until':time.time()+63,'basis':'documented_minimum_interval'};db.update(pause,value)if db.get(pause)else db.once(pause,value)
   return r.json()
  raise RuntimeError('Read deadline; durable pages retained')
 if 'list'not in s:
  value=read('/api/finance/v1/sales-reports/list',{'dateFrom':'2026-11-01','dateTo':'2026-12-06T23:59:59','period':'weekly','limit':1000,'offset':0})
  if value is False:return
  if value is not None and(not isinstance(value,list)or len(value)>=1000):raise RuntimeError('Report list incomplete')
  s['list']=value or[];save()
 for report in s['list']:
  rid=str(report['reportId']);v=s['reports'].setdefault(rid,{'metadata':report,'rows':[],'shared_rows':[],'pages':[],'rrdId':0,'status':'reading'})
  while v['status']=='reading':
   rows=read('/api/finance/v1/sales-reports/detailed/'+rid,{'limit':100000,'rrdId':v['rrdId'],'fields':FIELDS})
   if rows is False:return
   if not rows:v['status']='complete';v['terminal_204_or_empty']=True;save();break
   if not isinstance(rows,list):raise RuntimeError('Invalid detail shape')
   v['rows'] +=[x for x in rows if str(x.get('nmId'))in wanted]
   v['shared_rows'] +=[x for x in rows if not x.get('nmId')and any(float(x.get(k)or 0)for k in('paidStorage','deduction','paidAcceptance','penalty'))]
   nxt=max(int(x['rrdId'])for x in rows)
   if nxt<=v['rrdId']:raise RuntimeError('Cursor did not advance')
   v['pages'].append({'received':len(rows),'matching':sum(str(x.get('nmId'))in wanted for x in rows),'observed_at':stamp()});v['rrdId']=nxt;save()
 s.update(status='complete',finished_at=stamp());s.pop('waiting',None);save();print('Exact item finance report-ID evidence saved; no provider changes')
if __name__=='__main__':main()

