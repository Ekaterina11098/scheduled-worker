"""One owner-approved seven-item seller price reduction. No advertising endpoints."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:fur_prices7:2026-12-04:v1'
SOURCE='ip_agent:fur_liquidation_plan:2026-12-04:v1:read'
HOST='discounts-prices-api.wildberries.ru'
ITEMS=[(997991777,'38-FurManizhka-white',3690,8550,50),(997991776,'37-FurManizhka-dbrown',3690,8550,50),(997991778,'39-FurManizhka-black',3690,8550,50),(493938316,'1-FurPanama-grey',2490,8145,55),(493953809,'12-FurScarf-coffee',2490,9500,50),(493953813,'19-FurScarf-leo',1490,6650,50),(493953815,'21-FurBigScarf-gray',1690,4750,50)]
APPROVAL=dict(status='approved',cabinet='token_2',targets=[dict(nm=n,sku=a,seller_rub=t)for n,a,t,_,_ in ITEMS],advertising=False,funding=False,telegram=False,owner_instruction='Давай пока снизим цену, не будем объединять рекламу и снижение цены, посмотрим, насколько получится все распродать с помощью распродажи.',expires_at='2026-12-04T20:59:59+00:00')
BODY={'data':[dict(nmID=n,price=t*2,discount=50)for n,a,t,p,d in ITEMS]}

def project(data,target=False):
 rows=data['data']['listGoods']; ps={x['nmID']:x for x in rows}
 if len(rows)!=7 or set(ps)!={x[0]for x in ITEMS}:raise ValueError('Exact seven item coverage')
 out=[]
 for n,a,t,p,d in ITEMS:
  r=ps[n]
  if r['vendorCode'].casefold()!=a.casefold()or r['currencyIsoCode4217']!='RUB'or r.get('clubDiscount')!=0 or len(r['sizes'])!=1 or r.get('editableSizePrice',False):raise ValueError('Identity/currency/club/size guard')
  z=r['sizes'][0];ep,ed=(2*t,50)if target else(p,d)
  if z['price']!=ep or r['discount']!=ed or abs(z['discountedPrice']-ep*(100-ed)/100)>.001 or z['clubDiscountedPrice']!=z['discountedPrice']:raise ValueError('Price baseline/target changed')
  out.append(dict(nm=n,sku=a,base_rub=z['price'],discount=r['discount'],seller_rub=z['discountedPrice'],club_discount=r['clubDiscount'],size_id=z['sizeID']))
 return out

class Runner:
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+5400
  self.s=dict(status='preflight',started_at=stamp(),steps={},wb_write_attempts=0,advertising_requests=0,budget_requests=0,telegram_sends=0)
  self.next_allowed=0
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact price-only approval changed/expired')
 def wait(self,path):
  key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest()
  until=max(self.next_allowed,float((self.db.get(key)or{}).get('until',0)),float((self.db.get('wb-price-category:token_2:until')or{}).get('until',0)))
  if until>self.deadline:raise RuntimeError('Provider wait outside bounded execution')
  self.s.update(status='waiting_provider',wait_endpoint=path,resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());self.save()
  while until>time.time():
   time.sleep(min(25,max(.1,until-time.time())));self.guard()
 def call(self,label,path,method='GET',body=None,params=None):
  allowed={('POST','/api/v2/upload/task'),('POST','/api/v2/list/goods/filter'),('GET','/api/v2/history/tasks'),('GET','/api/v2/history/goods/task')}
  if(method,path)not in allowed:raise PermissionError('Price endpoints only')
  write=path=='/api/v2/upload/task'
  if write and(body!=BODY or self.s['steps'].get('upload')):raise PermissionError('No changed payload or replay')
  for attempt in range(3):
   self.guard();self.wait(path)
   if write:
    age=time.time()-datetime.datetime.fromisoformat(self.s['baseline_at']).timestamp()
    if not 0<=age<=1800:raise ValueError('Price baseline older than30min; no write')
    self.s['steps']['upload']=dict(status='submitting',body=body,submitted_at=stamp());self.s['wb_write_attempts']+=1;self.save()
   # All price methods share the base-token category interval, also respect provider headers.
   self.next_allowed=time.time()+905
   self.db.put('wb-price-category:token_2:until',dict(until=self.next_allowed,basis='documented shared15min interval'))
   try:r=requests.request(method,'https://'+HOST+path,headers={'Authorization':self.wb.token},params=params,json=body,timeout=(10,70),allow_redirects=False)
   except requests.RequestException:
    if write:self.s['steps']['upload']['status']='uncertain';self.save()
    raise RuntimeError('Network outcome uncertain; upload never replayed')
   raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=0
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   self.next_allowed=max(self.next_allowed,time.time()+delay+5)
   self.db.put('wb-price-category:token_2:until',dict(until=self.next_allowed,basis='documented interval and provider header'))
   try:data=r.json()
   except ValueError:data={'unparseable':True}
   self.s[label]=dict(http=r.status_code,data=data,observed_at=stamp());self.save()
   if r.status_code==429:
    if write:self.s['steps']['upload']['status']='definite429';self.save()
    continue
   if write:
    self.s['steps']['upload'].update(status='accepted'if r.status_code in(200,208)and not data.get('error')else'not_confirmed',http=r.status_code,response=data);self.save()
   if r.status_code not in(200,208)or data.get('error')or data.get('unparseable'):raise RuntimeError('WB price HTTP'+str(r.status_code)+' '+path+'; no automatic replay')
   return data
  raise RuntimeError('Bounded definite429 retries exhausted')
 def execute(self):
  self.guard();self.wb.identity()
  src=self.db.get(SOURCE)or{}
  if src.get('status')!='complete':raise ValueError('Completed dated baseline required')
  baseline=src['prices'];age=time.time()-datetime.datetime.fromisoformat(baseline['observed_at']).timestamp()
  if not 0<=age<=1500:raise ValueError('Saved price baseline too old; no writes')
  self.s.update(before=project(baseline['data']),baseline_at=baseline['observed_at'],baseline_source=SOURCE,body=BODY)
  self.next_allowed=datetime.datetime.fromisoformat(baseline['observed_at']).timestamp()+905;self.save()
  upload=self.call('upload_response','/api/v2/upload/task','POST',BODY)
  task=upload.get('data',{}).get('id')
  if not isinstance(task,int)or task<=0:raise ValueError('Missing uploadID; no replay')
  self.s.update(upload_id=task,status='accepted_waiting_readback');self.save()
  history=self.call('upload_history','/api/v2/history/tasks',params={'uploadID':task})
  h=history.get('data',{})
  self.s['processing_summary']=h;self.save()
  after=self.call('price_readback','/api/v2/list/goods/filter','POST',{'nmList':[x[0]for x in ITEMS]})
  try:actual=project(after,True)
  except ValueError:
   self.call('upload_details','/api/v2/history/goods/task',params={'uploadID':task,'limit':1000,'offset':0})
   raise ValueError('Actual seven prices not all confirmed; no resubmission')
  if [x['size_id']for x in actual]!=[x['size_id']for x in self.s['before']]:raise ValueError('Size identity changed')
  if h.get('status')!=3 or h.get('overAllGoodsNumber')!=7 or h.get('successGoodsNumber')!=7:raise ValueError('Actual prices match but processing summary needs review')
  self.s.update(after=actual,status='verified_all7',readback_at=self.s['price_readback']['observed_at'],finished_at=stamp());self.save()
  self.db.put(ROOT+':verified_summary',dict(status='verified_all7',upload_id=task,readback_at=self.s['readback_at'],items=actual,advertising_requests=0,budget_requests=0,telegram_sends=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',fulfilled_at=stamp()))
 def run(self):
  if self.db.get(ROOT+':execution'):raise SystemExit('Existing execution retained; do not replay')
  if not self.db.put(ROOT+':execution',self.s,once=True):raise SystemExit('Claim already exists')
  try:self.execute()
  except Exception as e:
   self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__,finished_at=stamp());self.save();raise
  print(json.dumps({k:self.s.get(k)for k in('status','upload_id','wb_write_attempts','readback_at')}))

if __name__=='__main__':Runner().run()

