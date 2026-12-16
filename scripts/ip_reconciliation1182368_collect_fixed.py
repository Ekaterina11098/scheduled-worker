"""Read-only act1182368 evidence. Exact seller, no mutation endpoints."""
import sys,json,time,datetime,hashlib,requests,base64,re
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
K='ip_agent:reconciliation1182368:2026-12-16:v3:collect';class DurableState(State):
 def put(self,key,value,once=False):
  from pathlib import Path
  folder=Path('/tmp/reconciliation-private');folder.mkdir(exist_ok=True)
  blob=json.dumps(value,ensure_ascii=False);(folder/(hashlib.sha256(key.encode()).hexdigest()+'.json')).write_text(blob,encoding='utf-8')
  if isinstance(value,dict)and isinstance(value.get('data'),list)and len(value['data'])>500:
   refs=[]
   for start in range(0,len(value['data']),500):
    sub=key+':part:'+str(start);self.put(sub,dict(data=value['data'][start:start+500],observed_at=value.get('observed_at')));refs.append(sub)
   value={k:v for k,v in value.items()if k!='data'}|dict(part_keys=refs,row_count=len(value['data']))
  for attempt in range(4):
   try:
    result=super().put(key,value,once)
    check=self.get(key)
    if check is None:raise RuntimeError('Persistence readback missing')
    return result
   except Exception:
    if attempt==3:raise
    time.sleep(5*(attempt+1))
db=DurableState();wb=ReadWB(db,'token_2');wb.identity()
if db.get(K):raise RuntimeError('Existing collection retained')
s=dict(status='reading',started_at=stamp(),wb_writes=0,telegram=0,detail_chunks=[],doc_chunks=[],download_keys=[],errors=[])
db.put(K,s,once=True)
def save():db.put(K,s)
allowed={('POST','finance-api.wildberries.ru','/api/finance/v1/sales-reports/detailed'),('GET','documents-api.wildberries.ru','/api/v1/documents/list'),('GET','documents-api.wildberries.ru','/api/v1/documents/download')}
def call(label,method,host,path,params=None,body=None):
 if(method,host,path)not in allowed:raise PermissionError('Read boundary')
 key='wb-pause:'+hashlib.sha256((wb.token+host+path).encode()).hexdigest()
 until=float((db.get(key)or{}).get('until',0))
 if until-time.time()>120:s['errors'].append(dict(label=label,status='cooldown',until=until));save();return None
 while until>time.time():time.sleep(min(20,until-time.time()))
 for attempt in range(2):
  r=requests.request(method,'https://'+host+path,headers={'Authorization':wb.token},params=params,json=body,timeout=(10,120),allow_redirects=False)
  try:d=r.json()if r.content else None
  except ValueError:d={'non_json':True}
  if r.status_code==429:
   delay=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or'60'
   try:delay=float(delay)
   except ValueError:delay=60
   until=time.time()+delay+5;db.put(key,dict(until=until,basis='provider_header'))
   if delay<=120 and attempt==0:time.sleep(min(60,delay+5));continue
  if r.status_code not in(200,204):
   err={k:str(d[k])[:800]for k in('title','detail','message','status','origin','requestId')if isinstance(d,dict)and k in d};s['errors'].append(dict(label=label,http=r.status_code,error=err,retry_after=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')));save();return None
  return dict(http=r.status_code,data=d,observed_at=stamp())
 return None
try:
 fields=['reportId','dateFrom','dateTo','createDate','currency','reportType','rrdId','docTypeName','sellerOperName','retailAmount','forPay','deliveryService','penalty','additionalPayment','rebillLogisticCost','paidStorage','deduction','paidAcceptance','acquiringFee','vw','vwNds','saleDt','rrDate','bonusTypeName','utdUcdNumber','utdUcdDate','cashbackAmount','cashbackDiscount','cashbackCommissionChange']
 cursor=0
 for i in range(20):
  v=call('details_'+str(i),'POST','finance-api.wildberries.ru','/api/finance/v1/sales-reports/detailed',body=dict(dateFrom='2026-01-01',dateTo='2026-10-31T23:59:59',period='weekly',limit=100000,rrdId=cursor,fields=fields))
  if v is None:break
  key=K+':details:'+str(i);db.put(key,v);s['detail_chunks'].append(dict(key=key,http=v['http'],count=len(v['data'])if isinstance(v['data'],list)else None));save()
  if v['http']==204:s['details_complete']=True;break
  if not isinstance(v['data'],list)or not v['data']:raise ValueError('Unexpected details shape')
  last=v['data'][-1].get('rrdId')
  if not last or last<=cursor:raise ValueError('Non-advancing financial cursor')
  cursor=last;s['next_rrdId']=cursor;save()
  # Basic Finance token permits two requests/day, twelve hours apart.
  db.put('wb-pause:'+hashlib.sha256((wb.token+'finance-api.wildberries.ru'+'/api/finance/v1/sales-reports/detailed').encode()).hexdigest(),dict(until=time.time()+43205,basis='documented basic-token12h interval'))
 src=db.get('ip_agent:reconciliation1182368:2026-12-16:v1:finance_access')or{}
 docs=src.get('results',{}).get('documents',{}).get('data',{}).get('data',{}).get('documents',[])
 for offset in range(50,5050,50):
  v=call('documents_'+str(offset),'GET','documents-api.wildberries.ru','/api/v1/documents/list',params=dict(beginTime='2026-01-01',endTime='2026-11-01',limit=50,offset=offset,locale='ru',sort='date',order='desc'))
  if v is None:break
  part=v['data'].get('data',{}).get('documents',[]);key=K+':docs:'+str(offset);db.put(key,v);s['doc_chunks'].append(dict(key=key,count=len(part)));docs+=part;save()
  if len(part)<50:s['documents_complete']=True;break
  time.sleep(11)
 unique={d['serviceName']:d for d in docs};s['documents_found']=len(unique);db.put(K+':document_index',list(unique.values()));save()
 # Download exact suspicious references first, plus report forms already indexed.
 needles=['686218893','771379129','81737728','7677384','7685249','7702056','7760792','7948483','8614909']
 targets=[d for d in unique.values()if any(n in d.get('name','')or n in d['serviceName']for n in needles)]
 for i,d in enumerate(targets):
  ext=next((x for x in d.get('extensions',[])if x in('zip','xlsx','pdf','xml')),None)
  if not ext:continue
  time.sleep(11);v=call('download_'+d['serviceName'],'GET','documents-api.wildberries.ru','/api/v1/documents/download',params=dict(serviceName=d['serviceName'],extension=ext))
  if v is None:break
  key=K+':download:'+str(i);db.put(key,dict(document=d,response=v));s['download_keys'].append(key);save()
 s['persistence']='chunk500+local-before-save+retry4+readback';s['status']='complete'if s.get('details_complete')and s.get('documents_complete')else'partial'
except Exception as e:s.update(status='attention',error=str(e)if isinstance(e,(ValueError,PermissionError))else type(e).__name__)
s['finished_at']=stamp();save();print(json.dumps({k:s.get(k)for k in('status','documents_found','detail_chunks','errors','wb_writes')}))
