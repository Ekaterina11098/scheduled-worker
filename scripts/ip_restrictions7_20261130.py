"""Create/configure exact two-SKU search draft. No funding or start until amount agreed."""
import sys,json,copy,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:restrictions7:2026-11-30:v1';HOST='advert-api.wildberries.ru';SHA='935dd7299c1aee88c0ac5ebf11df535cda025b0d108c8c7205b2449bab6edc42'
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def project(c):return {k:c[k]for k in('advertId','status','currency','settings','restrictions')}|{'nms':sorted(c['nms'],key=lambda n:n['nmId'])}
class Runner:
 def __init__(self):
  self.db=State();self.a=self.db.get(ROOT+':approval');self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600;self.s=dict(status='preflight',steps={},wb_write_attempts=0,telegram_sends=0,created_id=None,started_at=stamp())
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if not self.a or self.a.get('status')!='approved' or self.a.get('removals')!={'41519685':[493938319,493938320,493938323,493938326],'42292485':[997991776,997991777]} or self.a.get('pause')!=39410834 or any(self.a.get(k)is not False for k in ('bid_writes','budget_writes','other_writes','telegram')):raise PermissionError('Exact owner scope missing')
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
  ids=[35654841,36514081,37155100,37363108,37757330,39410834,39483230,39634287,40192945,40428505,40428689,41519685,41519741,42139004,42197035,42197457,42215512,42215760,42292485]
  before=self.configs(ids);self.s.update(before=before,before_at=stamp(),planned={});self.save()
  # No bid/budget/settings mutation endpoints exist in this executor.
  self.s['planned']['pause']=dict(path='/adv/v0/pause',body=None,params={'id':39410834})
  self.save()
  if before['39410834']['status']==9:self.call('/adv/v0/pause',params={'id':39410834},step='pause')
  elif before['39410834']['status']!=11:raise ValueError('Unexpected pause source status')
  for cid,nms in self.a['removals'].items():
   c=before[cid]
   if c['status']not in(9,11)or not c['restrictions']['canChangeNms']:raise ValueError('Unexpected membership status/permission')
   present={n['nmId']for n in c['nms']};delete=sorted(set(nms)&present)
   if not delete:continue
   step='remove_'+cid;body={'nms':[{'advert_id':int(cid),'nms':{'add':[],'delete':delete}}]}
   self.s['planned'][step]=dict(path='/adv/v0/auction/nms',body=body,params=None);self.save()
   try:self.call('/adv/v0/auction/nms','PATCH',body,step=step)
   except RuntimeError:
    if self.s['steps'].get(step,{}).get('status')=='rejected':self.s.setdefault('blocked_items',[]).append(dict(campaign=int(cid),nm_ids=delete,error=self.s.get('last_error')));continue
    raise
  after=self.configs(ids);self.s.update(after=after,readback_at=stamp());self.save()
  verified=[];differences=[]
  for cid,c in before.items():
   expected=copy.deepcopy(c)
   if cid=='39410834':expected['status']=11
   step='remove_'+cid
   if self.s['steps'].get(step,{}).get('status')=='accepted':expected['nms']=[n for n in c['nms']if n['nmId']not in self.a['removals'][cid]]
   if project(expected)!=project(after[cid]):differences.append(cid)
  for cid,nms in self.a['removals'].items():
   actual={n['nmId']for n in after[cid]['nms']}
   verified.extend(dict(campaign=int(cid),nm=nm,kind='remove')for nm in nms if nm not in actual)
  if after['39410834']['status']==11:verified.append(dict(campaign=39410834,kind='pause'))
  self.s.update(verified=verified,verified_count=len(verified),unexpected_differences=differences,bid_requests=0,budget_requests=0)
  self.s['status']='verified_all7'if len(verified)==7 and not differences else'verified_partial'if not differences else'attention';self.save()
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution; never replay')
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','verified_count','error','wb_write_attempts')}))
if __name__=='__main__':Runner().run()
