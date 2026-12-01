"""Owner-approved seven removals from42139004 only. No funding, bid, status, or Telegram calls."""
import sys,json,copy,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:remove7:2026-12-01:v1';HOST='advert-api.wildberries.ru'
REMOVE={320248210:'141-PamelaBag-brown',491571633:'523-AngelaBag-black',240397006:'100-RoseBag-beige',320255961:'144-SamiraBag-brown',437651967:'516-EleanoraBag-crem',993164145:'52-NoelBag-fuchsia',412111405:'330-BeatriceBag-blue'}
APPROVAL=dict(status='approved',cabinet='token_2',campaign=42139004,remove=sorted(REMOVE),already_removed=269945756,owner_instruction='сделай: исключения из приложенного PNG только42139004',expires_at='2026-12-02T20:59:59+00:00',bids=False,budgets=False,status_changes=False,telegram=False)
def project(c):return {k:c[k]for k in('advertId','status','currency','settings','restrictions')}|{'nms':sorted(c['nms'],key=lambda n:n['nmId'])}
class Runner:
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600;self.s=dict(status='preflight',steps={},wb_write_attempts=0,telegram_sends=0,started_at=stamp())
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/api/advert/v3/adverts')};writes={('PATCH','/adv/v0/auction/nms')}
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

 def execute(self):
  self.guard();self.wb.identity()
  ids=[35654841,36514081,37155100,37363108,37757330,39410834,39483230,39634287,40192945,40428505,40428689,41519685,41519741,42139004,42197035,42197457,42215512,42215760,42292485]
  before=self.configs(ids);c=before['42139004'];members={n['nmId'] for n in c['nms']}
  if c['currency']!='RUB' or c['settings']['paymentType']!='cpc':raise ValueError('Cabinet/campaign configuration mismatch')
  if 269945756 in members:raise ValueError('Previously excluded98 unexpectedly present; no expanded replay')
  if len(members)!=len(c['nms']):raise ValueError('Duplicate members')
  remove=members&set(REMOVE);remaining=members-remove
  if not remaining:raise ValueError('Would empty campaign')
  self.s.update(before=before,before_at=stamp(),planned={},removed=sorted(remove),already_absent=sorted(set(REMOVE)-members),expected_members=sorted(remaining));self.save()
  if remove:
   body={'nms':[{'advert_id':42139004,'nms':{'add':[],'delete':sorted(remove)}}]}
   self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=body,params=None);self.save()
   self.call('/adv/v0/auction/nms','PATCH',body,step='membership')
   after=self.configs(ids)
  else:after=before
  expected=copy.deepcopy(before);expected['42139004']['nms']=[n for n in c['nms'] if n['nmId']in remaining]
  differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,verified_member_count=len(remaining),status='verified_all7'if not differences else'attention',bid_requests=0,budget_requests=0,status_requests=0)
  self.save()
  if differences:raise ValueError('Unexpected readback differences')
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  self.db.put(ROOT+':verified_summary',dict(status='verified_all7',campaign=42139004,removed=sorted(remove),already_absent=self.s['already_absent'],members=len(remaining),readback_at=self.s['readback_at'],other_differences=[]))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution, never replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','verified_member_count','wb_write_attempts')}))
if __name__=='__main__':Runner().run()
