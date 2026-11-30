"""Create/configure exact two-SKU search draft. No funding or start until amount agreed."""
import sys,json,copy,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:restrictions7:2026-11-30:v2';HOST='advert-api.wildberries.ru';SHA='935dd7299c1aee88c0ac5ebf11df535cda025b0d108c8c7205b2449bab6edc42'
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def project(c):return {k:c[k]for k in('advertId','status','currency','settings','restrictions')}|{'nms':sorted(c['nms'],key=lambda n:n['nmId'])}
class Runner:
 def __init__(self):
  self.db=State();self.a=self.db.get(ROOT+':approval');self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600;self.s=dict(status='preflight',steps={},wb_write_attempts=0,telegram_sends=0,created_id=None,started_at=stamp())
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if not self.a or self.a.get('status')!='approved' or self.a.get('removals')!={'41519685':[493938319,493938320,493938323,493938326]} or self.a.get('pause')!=42292485 or any(self.a.get(k)is not False for k in ('bid_writes','budget_writes','other_writes','telegram')):raise PermissionError('Exact owner scope missing')
  if self.db.get(ROOT+':approval')!=self.a or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(self.a['expires_at']):raise PermissionError('Approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/adv/v1/promotion/count'),('GET','/api/advert/v3/adverts'),('POST','/api/advert/v2/budget')};writes={('GET','/adv/v0/pause'),('PATCH','/adv/v0/auction/nms')}
  if (method,path)not in(writes if step else reads):raise PermissionError('Endpoint boundary: no funding/start/status APIs')
  if step and dict(path=path,body=body,params=params)!=self.s['planned'][step]:raise PermissionError('Write scope mismatch')
  key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest()
  for attempt in range(3):
   self.guard();until=float((self.db.get(key)or{}).get('until',0))
   if until>self.deadline:raise RuntimeError('Cooldown exceeds bounded execution')
   while until>time.time():
    self.s.update(status='waiting_provider',wait_endpoint=path,resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());self.save();time.sleep(min(25,max(.1,until-time.time())));self.guard()
   if step:
    if self.s['steps'].get(step,{}).get('status')in('submitting','accepted','uncertain'):raise RuntimeError('Write result exists, never replay')
    if step=='create'and time.time()-datetime.datetime.fromisoformat(self.s['stock_observed_at']).timestamp()>1800:raise ValueError('Stock preflight expired before creation')
    self.s['steps'][step]=dict(status='submitting',path=path,body=body,params=params,submitted_at=stamp());self.s['wb_write_attempts']+=1;self.save()
   try:r=requests.request(method,'https://'+HOST+path,headers={'Authorization':self.wb.token},params=params,json=body,timeout=(10,70),allow_redirects=False)
   except requests.RequestException:
    if step:self.s['steps'][step]['status']='uncertain';self.save()
    raise RuntimeError('Unknown request result; no recreation/replay')from None
   try:data=r.json()if r.content else{}
   except ValueError:data={'unparseable':True}
   raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=0
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or r.headers.get('X-Ratelimit-Remaining')=='0':self.db.put(key,dict(until=time.time()+max(3,delay)+5,basis='provider_header'))
   if r.status_code==429:
    if step:self.s['steps'][step].update(status='rejected429',http=429)
    self.s.setdefault('definite429',[]).append(dict(path=path,retry_after=delay,at=stamp()));self.save();continue
   if not r.ok or isinstance(data,dict)and data.get('unparseable'):
    self.s['last_error']=dict(path=path,http=r.status_code,response=data)
    if step:self.s['steps'][step].update(status='uncertain'if r.status_code>=500 or r.ok else'rejected',http=r.status_code,response=data)
    self.save();raise RuntimeError('WB HTTP'+str(r.status_code)+' '+path)
   if step:self.s['steps'][step].update(status='accepted',response=data,accepted_at=stamp());self.save()
   return data
  raise RuntimeError('Bounded429retries exhausted')
 def configs(self,ids):
  d=self.call('/api/advert/v3/adverts',params={'advertIds':','.join(map(str,sorted(ids)))})
  if d.get('next')or {c['advertId']for c in d['adverts']}!=set(ids):raise ValueError('Configuration coverage')
  return {str(c['advertId']):c for c in d['adverts']}
 def verify_new(self,c,require_rate=True):
  if c['status']not in(4,11)or c['currency']!='RUB'or c['settings']!={'name':self.a['name'],'placements':['search'],'paymentType':'cpc'}:raise ValueError('New draft is not exact search-only CPC configuration')
  if {n['nmId']for n in c['nms']}!={a['nm']for a in self.a['items']}or any(n['subject']['id']!=756 for n in c['nms']):raise ValueError('New membership/category mismatch')
  if require_rate and any(n['bids']!=[{'type':'search','value':175}]for n in c['nms']):raise ValueError('Exact175search bids not verified')

 def execute(self):
  self.guard();self.wb.identity()
  old=self.db.get('ip_agent:restrictions7:2026-11-30:v1:execution')or{}
  if old.get('steps',{}).get('remove_42292485',{}).get('status')not in ('rejected429',None):raise ValueError('Inspect old manishki write outcome first')
  if old.get('steps',{}).get('pause',{}).get('status')!='accepted' or old.get('steps',{}).get('remove_41519685',{}).get('status')!='accepted':raise ValueError('Prior accepted steps missing; do not replay')
  before=old['before'];ids=sorted(map(int,before))
  self.s.update(before=before,prior_execution='ip_agent:restrictions7:2026-11-30:v1:execution',planned={'pause_manishki':dict(path='/adv/v0/pause',body=None,params={'id':42292485})});self.save()
  self.call('/adv/v0/pause',params={'id':42292485},step='pause_manishki')
  after=self.configs(ids);expected=copy.deepcopy(before)
  expected['39410834']['status']=11;expected['42292485']['status']=11
  expected['41519685']['nms']=[n for n in expected['41519685']['nms']if n['nmId']not in [493938319,493938320,493938323,493938326]]
  differences=[cid for cid in before if project(expected[cid])!=project(after[cid])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all6'if not differences else'attention',verified_count=6 if not differences else 0,bid_requests=0,budget_requests=0,manishki_members_preserved=project(before['42292485'])['nms']==project(after['42292485'])['nms']);self.save()
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution; never replay')
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','verified_count','error','wb_write_attempts')}))
if __name__=='__main__':Runner().run()
