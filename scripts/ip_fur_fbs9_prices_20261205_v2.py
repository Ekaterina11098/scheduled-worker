"""Owner-approved nine final seller prices. Price API only; durable no-replay receipts."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:fur_fbs9_prices:2026-12-05:v2'
SOURCE='ip_agent:fur_fbs9:2026-12-05:v1:quotes';HOST='discounts-prices-api.wildberries.ru'
ITEMS=[(493938316,'1-FurPanama-grey',1730),(493938318,'3-FurPanama-coffee',1730),(493938320,'5-FurPanama-beige',1730),(493938322,'7-FurPanama-blue',1730),(493938326,'15-FurPanama-cream',1890),(493953813,'19-FurScarf-leo',1670),(493953814,'20-FurBigScarf-khaki',1810),(493953815,'21-FurBigScarf-gray',1540),(493953816,'22-FurBigScarf-redrice',1810)]
NMS=[x[0]for x in ITEMS]
APPROVAL=dict(status='approved',cabinet='token_2',targets=[dict(nm=n,sku=a,seller_rub=t)for n,a,t in ITEMS],advertising=False,funding=False,telegram=False,api_only=True,owner_instruction='Поставить цены из столбца Предложение на9артикулов через API; рекламу не запускать; проверить применение и карантин',expires_at='2026-12-05T20:59:59+00:00')
FINAL={'data':[dict(nmID=n,price=4325 if n in(493938318,493938320)else 4200 if n==493938326 else 4525 if n==493953816 else t*2,discount=60 if n in(493938318,493938320,493953816)else 55 if n==493938326 else 50)for n,a,t in ITEMS]}
# WB explicitly rejects >2x reductions. Only blue needs a bounded intermediate price.
FIRST=json.loads(json.dumps(FINAL))
next(x for x in FIRST['data']if x['nmID']==493938322)['price']=5000
BLUE={'data':[dict(nmID=493938322,price=3460,discount=50)]}
def project(data):
 r=data['data']['listGoods']; ps={x['nmID']:x for x in r}
 if len(r)!=9 or set(ps)!=set(NMS):raise ValueError('Nine item coverage')
 out=[]
 for n,a,t in ITEMS:
  x=ps[n]
  if x['vendorCode'].casefold()!=a.casefold()or x['currencyIsoCode4217']!='RUB'or x.get('clubDiscount')!=0 or len(x['sizes'])!=1 or x.get('editableSizePrice',False):raise ValueError('Identity/currency/club/size guard')
  z=x['sizes'][0]
  if z['clubDiscountedPrice']!=z['discountedPrice']:raise ValueError('Club price mismatch')
  out.append(dict(nm=n,sku=a,base_rub=z['price'],discount=x['discount'],seller_rub=z['discountedPrice'],size_id=z['sizeID'],club_discount=0))
 return out
def matches(rows,body):
 ps={r['nm']:r for r in rows}
 return all(ps[b['nmID']]['base_rub']==b['price']and ps[b['nmID']]['discount']==b['discount']and abs(ps[b['nmID']]['seller_rub']-b['price']*(100-b['discount'])/100)<.001 for b in body['data'])
class Runner:
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600;self.next_allowed=0
  self.s=dict(status='preflight',started_at=stamp(),steps={},wb_write_attempts=0,advertising_requests=0,budget_requests=0,telegram_sends=0)
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact API price-only approval changed/expired')
 def wait(self,path):
  key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest()
  until=max(self.next_allowed,float((self.db.get(key)or{}).get('until',0)),float((self.db.get('wb-price-category:token_2:until')or{}).get('until',0)))
  if until>self.deadline:raise RuntimeError('Wait outside bounded task')
  self.s.update(status='waiting_provider',wait_endpoint=path,resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());self.save()
  while until>time.time():time.sleep(min(25,max(.1,until-time.time())));self.guard()
 def call(self,label,path,method='GET',body=None,params=None):
  allowed={('POST','/api/v2/upload/task'),('POST','/api/v2/list/goods/filter'),('GET','/api/v2/history/tasks'),('GET','/api/v2/history/goods/task'),('GET','/api/v2/quarantine/goods')}
  if(method,path)not in allowed:raise PermissionError('Price API endpoints only')
  write=path=='/api/v2/upload/task'
  if write and(label not in('first','blue_final')or body!=({'first':FIRST,'blue_final':BLUE}[label])or self.s['steps'].get(label)):raise PermissionError('No unapproved payload or replay')
  for attempt in range(3):
   self.guard();self.wait(path)
   if write:
    age=time.time()-datetime.datetime.fromisoformat(self.s['baseline_at']).timestamp()
    if not 0<=age<=1800:raise ValueError('Price baseline aged; no writes')
    self.s['steps'][label]=dict(status='submitting',body=body,submitted_at=stamp());self.s['wb_write_attempts']+=1;self.save()
   self.next_allowed=time.time()+905
   self.db.put('wb-price-category:token_2:until',dict(until=self.next_allowed,basis='documented shared15min interval'))
   try:r=requests.request(method,'https://'+HOST+path,headers={'Authorization':self.wb.token},params=params,json=body,timeout=(10,70),allow_redirects=False)
   except requests.RequestException:
    if write:self.s['steps'][label]['status']='uncertain';self.save()
    raise RuntimeError('Network outcome uncertain; never replay upload')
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
    if write:self.s['steps'][label]['status']='definite429';self.save()
    continue
   if write:self.s['steps'][label].update(status='accepted'if r.status_code in(200,208)and not data.get('error')else'not_confirmed',http=r.status_code,response=data);self.save()
   if r.status_code not in(200,208)or data.get('error')or data.get('unparseable'):raise RuntimeError('WB price HTTP'+str(r.status_code)+' '+path+'; no replay')
   return data
  raise RuntimeError('Bounded definite429 retries exhausted')
 def quarantine(self,label):
  data=self.call(label,'/api/v2/quarantine/goods',params={'limit':1000,'offset':0})
  rows=data.get('data',{}).get('quarantineGoods')
  if rows is None:raise ValueError('Unknown quarantine response shape')
  if len(rows)>=1000:raise ValueError('Quarantine pagination incomplete')
  own=[r for r in rows if r.get('nmID')in NMS];self.s[label+'_scope']=dict(items=own,count=len(own),full_page_checked=True);self.save()
  return own
 def check(self,label,body):
  data=self.call(label,'/api/v2/list/goods/filter','POST',{'nmList':NMS});rows=project(data)
  self.s.update(after=rows,baseline_at=self.s[label]['observed_at']);self.save()
  return matches(rows,body)
 def execute(self):
  self.guard();self.wb.identity();src=self.db.get(SOURCE)or{}
  if src.get('status')!='complete':raise ValueError('Dated quotes missing')
  baseline=src['prices'];age=time.time()-datetime.datetime.fromisoformat(baseline['observed_at']).timestamp()
  if not 0<=age<=1500:raise ValueError('Dated quotes too old')
  before=project(baseline['data'])
  if any(r['seller_rub']<=t for r,(_,_,t)in zip(before,ITEMS)):raise ValueError('Target not a reduction; recheck current prices')
  self.s.update(before=before,baseline_at=baseline['observed_at'],baseline_source=SOURCE,approved_final=FINAL,staged_blue_reason='WB documented rejection of price cut greater than2x;2500 intermediate,1730 final');self.next_allowed=datetime.datetime.fromisoformat(baseline['observed_at']).timestamp()+905;self.save()
  upload=self.call('first','/api/v2/upload/task','POST',FIRST);uid=upload.get('data',{}).get('id')
  if not isinstance(uid,int)or uid<=0:raise ValueError('Missing uploadID; no replay')
  self.s['first_upload_id']=uid;self.save()
  if not self.check('first_readback',FIRST):
   self.quarantine('first_quarantine')
   self.call('first_details','/api/v2/history/goods/task',params={'uploadID':uid,'limit':1000,'offset':0})
   self.s['verified_final_nms']=[r['nm']for r in self.s['after']if matches([r],{'data':[b for b in FINAL['data']if b['nmID']==r['nm']]})]
   self.save();raise RuntimeError('Partial application; inspect saved quarantine/details. No automatic replay or quarantine release endpoint.')
  upload=self.call('blue_final','/api/v2/upload/task','POST',BLUE);uid2=upload.get('data',{}).get('id')
  if not isinstance(uid2,int)or uid2<=0:raise ValueError('Missing blue uploadID; no replay')
  self.s['blue_upload_id']=uid2;self.save()
  if not self.check('final_readback',FINAL):
   self.quarantine('final_quarantine');self.call('blue_details','/api/v2/history/goods/task',params={'uploadID':uid2,'limit':1000,'offset':0});raise RuntimeError('Final price mismatch; never replay')
  own=self.quarantine('final_quarantine')
  if own:raise RuntimeError('Target prices match but own items remain in quarantine; not complete')
  self.s.update(status='verified_all9_no_quarantine',readback_at=self.s['final_readback']['observed_at'],finished_at=stamp());self.save()
  self.db.put(ROOT+':verified_summary',dict(status=self.s['status'],items=self.s['after'],quarantine_count=0,readback_at=self.s['readback_at'],advertising_requests=0,budget_requests=0,telegram_sends=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',fulfilled_at=stamp()))
 def run(self):
  if self.db.get(ROOT+':execution'):raise SystemExit('Existing execution retained; do not duplicate')
  if not self.db.put(ROOT+':execution',self.s,once=True):raise SystemExit('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__,finished_at=stamp());self.save();raise
  print(json.dumps({k:self.s.get(k)for k in('status','first_upload_id','blue_upload_id','readback_at')}))
if __name__=='__main__':Runner().run()
