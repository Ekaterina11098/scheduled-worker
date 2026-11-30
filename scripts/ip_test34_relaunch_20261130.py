"""Create/configure exact two-SKU search draft. No funding or start until amount agreed."""
import sys,json,copy,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:test34_relaunch:2026-11-30:v1';HOST='advert-api.wildberries.ru';SHA='935dd7299c1aee88c0ac5ebf11df535cda025b0d108c8c7205b2449bab6edc42'
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def project(c):return {k:c[k]for k in('advertId','status','currency','settings','restrictions')}|{'nms':sorted(c['nms'],key=lambda n:n['nmId'])}
class Runner:
 def __init__(self):
  self.db=State();self.a=self.db.get(ROOT+':approval');self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600;self.s=dict(status='preflight',steps={},wb_write_attempts=0,telegram_sends=0,created_id=None,started_at=stamp())
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  expected=json.loads(r'''{"status":"approved","cabinet":"token_2","campaign":42139004,"remove":[269945756],"members_before":[190450223,190450224,190450230,219632660,240397006,240435457,255197642,256223337,260171371,264714756,264715239,269945756,278356581,301009145,310020426,310037933,318353598,320248210,320255961,321001513,323132430,412111405,432477169,437649120,437650056,437651967,491571633,783874783,809062616,876583373,993164145,1007948810,1007948811,1123677453,1123677454],"bids_before":{"190450223":[{"type":"search","value":295}],"190450224":[{"type":"search","value":295}],"190450230":[{"type":"search","value":295}],"219632660":[{"type":"search","value":295}],"240397006":[{"type":"search","value":295}],"240435457":[{"type":"search","value":295}],"255197642":[{"type":"search","value":295}],"256223337":[{"type":"search","value":295}],"260171371":[{"type":"search","value":295}],"264714756":[{"type":"search","value":295}],"264715239":[{"type":"search","value":295}],"269945756":[{"type":"search","value":295}],"278356581":[{"type":"search","value":295}],"301009145":[{"type":"search","value":295}],"310020426":[{"type":"search","value":295}],"310037933":[{"type":"search","value":295}],"318353598":[{"type":"search","value":309}],"320248210":[{"type":"search","value":295}],"320255961":[{"type":"search","value":295}],"321001513":[{"type":"search","value":309}],"323132430":[{"type":"search","value":295}],"412111405":[{"type":"search","value":295}],"432477169":[{"type":"search","value":295}],"437649120":[{"type":"search","value":295}],"437650056":[{"type":"search","value":295}],"437651967":[{"type":"search","value":295}],"491571633":[{"type":"search","value":295}],"783874783":[{"type":"search","value":295}],"809062616":[{"type":"search","value":295}],"876583373":[{"type":"search","value":295}],"993164145":[{"type":"search","value":295}],"1007948810":[{"type":"search","value":295}],"1007948811":[{"type":"search","value":295}],"1123677453":[{"type":"search","value":295}],"1123677454":[{"type":"search","value":295}]},"expected_member_count":34,"placement":"search","payment":"cpc","deposit_rub":1500,"deposit_type":1,"start":true,"auto_topup":false,"other_campaigns":false,"telegram":false,"expires_at":"2026-12-01T20:59:59+00:00","owner_instruction":"Делай все по конечному плану42139004: исключить98; остальные34 поиск,177/133=309коп,прочие295; пополнение1500; безавтопополнения"}''')
  if self.a!=expected or self.db.get(ROOT+':approval')!=expected or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(expected['expires_at']):raise PermissionError('Exact owner approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/adv/v1/promotion/count'),('GET','/api/advert/v3/adverts'),('POST','/api/advert/v2/budget'),('GET','/adv/v1/balance')};writes={('POST','/adv/v1/budget/deposit'),('GET','/adv/v0/start'),('PATCH','/adv/v0/auction/nms')}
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


 def budget(self):
  d=self.call('/api/advert/v2/budget','POST',{'advertIds':[42139004]})
  if len(d['adverts'])!=1 or d['adverts'][0]['advertId']!=42139004 or d['adverts'][0]['currency']!='RUB':raise ValueError('Budget coverage/currency mismatch')
  return d['adverts'][0]['total']
 def validate(self,c,members,status):
  if c['status']!=status or c['currency']!='RUB' or c['settings']['placements']!=['search']or c['settings']['paymentType']!='cpc' or {n['nmId']for n in c['nms']}!=set(members):raise ValueError('Exact campaign configuration changed')
  if any(n['bids']!=self.a['bids_before'][str(n['nmId'])]for n in c['nms']):raise ValueError('Existing bid differs from owner approved unchanged rates')
 def execute(self):
  self.guard();self.wb.identity()
  ids=[35653441,36514081,37155100,37363108,37757330,39410834,39343230,39634287,40192945,40428505,40428689,41519685,41519741,42139004,42197035,42197457,42139004,42215760,42292345]
  before=self.configs(ids);members=set(self.a['members_before']);remaining=members-set(self.a['remove']);self.validate(before['42139004'],members,11)
  self.s.update(before=before,before_at=stamp(),planned={},expected_members=sorted(remaining));self.save()
  if len(remaining)!=34:raise ValueError('Expected34members')
  budget=self.budget();wallet=self.call('/adv/v1/balance');self.s.update(initial_budget=budget,wallet_before=wallet);self.save()
  if type(budget)is not int or not 0<=budget<=2:raise ValueError('Campaign budget differs from observed near-zero balance; inspect before funding')
  if wallet.get('currency')!='RUB'or wallet.get('net',0)<1500:raise ValueError('Insufficient native WB advertising balance; no bank charge')
  stock=self.wb.read('seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-11-30','end':'2026-11-30'},'pastPeriod':{'start':'2026-11-29','end':'2026-11-29'},'nmIds':sorted(remaining),'skipDeletedNm':False,'limit':1000,'offset':0})
  products={r['product']['nmId']:r['product']for r in stock['data']['products']}
  if set(products)!=remaining or any(p['stocks']['wb']<=0 for p in products.values()):raise ValueError('FBO coverage/availability changed; no expanded removals')
  self.s.update(stock_readback=products,stock_observed_at=stamp());self.save()
  body={'nms':[{'advert_id':42139004,'nms':{'add':[],'delete':sorted(self.a['remove'])}}]}
  self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=body,params=None);self.save()
  self.call('/adv/v0/auction/nms','PATCH',body,step='membership')
  mid=self.configs(ids);expected=copy.deepcopy(before);expected['42139004']['nms']=[n for n in before['42139004']['nms']if n['nmId']in remaining]
  if any(project(mid[k])!=project(expected[k])for k in expected):raise ValueError('Membership/other campaign readback mismatch; no funding')
  self.validate(mid['42139004'],remaining,11);self.s.update(membership_verified=True,membership_readback=mid,settings_verified=True);self.save()
  # Only native WB advertising wallet. Exactly1500 once. No fallback or auto-topup endpoints.
  amount=1500;deposit={'sum':amount,'type':1,'return':True}
  self.s['planned']['deposit']=dict(path='/adv/v1/budget/deposit',body=deposit,params={'id':42139004});self.save()
  receipt=self.call('/adv/v1/budget/deposit','POST',deposit,params={'id':42139004},step='deposit')
  actual=receipt.get('total')if isinstance(receipt,dict)else None
  if type(actual)is not int:actual=self.budget()
  if actual!=budget+1500:raise RuntimeError('Funding readback differs; no repeated deposit or start')
  self.s.update(funding_verified=True,funding_readback=receipt,funded_rub=1500,funded_at=stamp());self.save()
  self.s['planned']['start']=dict(path='/adv/v0/start',body=None,params={'id':42139004});self.save()
  self.call('/adv/v0/start',params={'id':42139004},step='start')
  after=self.configs(ids);expected['42139004']['status']=9
  differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.validate(after['42139004'],remaining,9)
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,verified_member_count=34,bid_requests=0,auto_topup_requests=0,other_campaign_writes=0,status='verified_active34'if not differences else'attention');self.save()
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution, never replay')
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','funded_rub','verified_member_count','wb_write_attempts')}))
if __name__=='__main__':Runner().run()

