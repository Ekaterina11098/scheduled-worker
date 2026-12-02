"""Owner-approved seven removals from42139004 only. No funding, bid, status, or Telegram calls."""
import sys,json,copy,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:apply_png7:2026-12-02:v1';HOST='advert-api.wildberries.ru'
RAISE=[(42139004,264715239,'search'),(42139004,1007948811,'search'),(42197035,264713479,'recommendations')]
ADD=[255477781,432460316]
APPROVAL=dict(status='approved',cabinet='token_2',archive=41519685,remove=[{'campaign':36514081,'nm':453951161}],raises=[{'campaign':c,'nm':n,'placement':p,'old':295,'target':309}for c,n,p in RAISE],add=[{'campaign':42215512,'nm':n,'placement':'recommendations','target':295}for n in ADD],owner_instruction='41519685 сразу в архив; остальное из PNG делай',expires_at='2026-12-03T20:59:59+00:00',budgets=False,telegram=False)
def project(c):return {k:c[k]for k in('advertId','status','currency','settings','restrictions')}|{'nms':sorted(c['nms'],key=lambda n:n['nmId'])}
class Runner:
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600;self.s=dict(status='preflight',steps={},wb_write_attempts=0,telegram_sends=0,started_at=stamp())
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/api/advert/v3/adverts')};writes={('PATCH','/adv/v0/auction/nms'),('PATCH','/api/advert/v1/bids'),('GET','/adv/v0/stop')}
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
  before=self.configs(ids);expected=copy.deepcopy(before)
  def config(cid):return before[str(cid)]
  def nm(cid,n):return next((x for x in config(cid)['nms']if x['nmId']==n),None)
  for c,n,p in RAISE:
   x=nm(c,n)
   if not x or x['bids']!=[{'type':p,'value':295}]or config(c)['status']!=9 or config(c)['currency']!='RUB'or config(c)['settings']['placements']!=[p]:raise ValueError('Approved baseline changed for bid target')
  if config(42215512)['settings']['placements']!=['recommendations']or config(42215512)['status']!=9:raise ValueError('Addition placement/status changed')
  if any(nm(42215512,n)for n in ADD):raise ValueError('Addition already present; inspect before partial replay')
  if not nm(36514081,453951161)or config(41519685)['status']not in(9,11)or {n['nmId']for n in config(41519685)['nms']}!={493938316}:raise ValueError('Restriction scope changed')
  needed=[453951161,493938316]+ADD+[n for c,n,p in RAISE]
  stock=self.wb.read('seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-02','end':'2026-12-02'},'pastPeriod':{'start':'2026-12-01','end':'2026-12-01'},'nmIds':needed,'skipDeletedNm':False,'limit':1000,'offset':0})
  products={x['product']['nmId']:x['product']for x in stock['data']['products']}
  if set(products)!=set(needed):raise ValueError('Stock scope incomplete')
  if any(products[n]['stocks']['wb']<=0 for n in ADD+[n for c,n,p in RAISE]):raise ValueError('Positive FBO needed for approved growth')
  if any(products[n]['stocks']['wb']!=0 for n in[453951161,493938316]):raise ValueError('Restriction FBO changed; no exclusions or archive')
  self.s.update(before=before,before_at=stamp(),stock=products,stock_at=stamp(),planned={});self.save()
  # Exactly one membership batch, one archive, one bid batch. No funding/start APIs.
  body={'nms':[{'advert_id':36514081,'nms':{'add':[],'delete':[453951161]}},{'advert_id':42215512,'nms':{'add':ADD,'delete':[]}}]}
  self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=body,params=None);self.save()
  self.call('/adv/v0/auction/nms','PATCH',body,step='membership')
  expected['36514081']['nms']=[n for n in expected['36514081']['nms']if n['nmId']!=453951161]
  subject=copy.deepcopy(config(42215512)['nms'][0]['subject'])
  for n in ADD:expected['42215512']['nms'].append({'nmId':n,'subject':subject,'bids':[{'type':'recommendations','value':295}]})
  self.s['planned']['archive']=dict(path='/adv/v0/stop',body=None,params={'id':41519685});self.save()
  self.call('/adv/v0/stop',params={'id':41519685},step='archive');expected['41519685']['status']=7
  groups={}
  for c,n,p in RAISE:groups.setdefault(c,[]).append({'nm_id':n,'bid_kopecks':309,'placement':'recommendation'if p=='recommendations'else p})
  groups[42215512]=[{'nm_id':n,'bid_kopecks':295,'placement':'recommendation'}for n in ADD]
  body={'bids':[{'advert_id':c,'nm_bids':v}for c,v in sorted(groups.items())]}
  self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=body,params=None);self.save()
  self.call('/api/advert/v1/bids','PATCH',body,step='bids')
  for c,n,p in RAISE:
   next(x for x in expected[str(c)]['nms']if x['nmId']==n)['bids']=[{'type':p,'value':309}]
  after=self.configs(ids)
  differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all7'if not differences else'attention',budget_requests=0,telegram_sends=0);self.save()
  if differences:raise ValueError('Unexpected final readback differences')
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  self.db.put(ROOT+':verified_summary',dict(status='verified_all7',readback_at=self.s['readback_at'],changes=APPROVAL,other_differences=[]))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution, never replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','verified_member_count','wb_write_attempts')}))
if __name__=='__main__':Runner().run()
