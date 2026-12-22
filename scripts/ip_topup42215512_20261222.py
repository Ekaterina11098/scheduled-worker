"""One owner-approved2000RUB deposit only, native WB wallet; independent budget readback."""
import sys,json,time,datetime
sys.path.insert(0,'scripts')
from ip_apply_png7_20261202 import Runner as Base
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:topup42215512:2026-12-22:v1'
APPROVAL=json.loads("{\"status\":\"approved\",\"cabinet\":\"token_2\",\"campaign\":42215512,\"amount_rub\":2000,\"deposit_type\":1,\"auto_topup\":false,\"other_campaigns\":false,\"advertising_changes\":false,\"telegram\":false,\"owner_instruction\":\"Owner approved only2000RUB to42215512 on20Dec; no other writes\",\"expires_at\":\"2026-12-22T20:59:59+00:00\"}")
class Apply(Base):
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600
  self.s=dict(status='preflight',steps={},wb_write_attempts=0,other_campaign_writes=0,auto_topup_requests=0,telegram_sends=0,started_at=stamp())
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact topup approval changed/expired')
 def save(self):self.db.put(ROOT+':execution',self.s)
 def call(self,path,method='GET',body=None,params=None,step=None):
  if step:
   if path!='/adv/v1/budget/deposit'or method!='POST'or step!='deposit'or body!={'sum':2000,'type':1,'return':True}or params!={'id':42215512}:raise PermissionError('Only exact2000RUB native deposit to42215512')
  elif(method,path)not in{('GET','/adv/v1/balance'),('GET','/adv/v1/promotion/count'),('POST','/api/advert/v2/budget')}:raise PermissionError('Read boundary; no start/status/bid/membership/price calls')
  if path=='/api/advert/v2/budget'and body!={'advertIds':[42215512]}:raise PermissionError('Only target budget read')
  # Parent no-replay machinery uses its own endpoint allowlist, extended only for this exact deposit.
  return self.native_call(path,method,body,params,step)
 def native_call(self,path,method,body,params,step):
  import hashlib,requests
  host='advert-api.wildberries.ru';key='wb-pause:'+hashlib.sha256((self.wb.token+host+path).encode()).hexdigest()
  for attempt in range(3):
   self.guard();until=float((self.db.get(key)or{}).get('until',0))
   if until>self.deadline:raise RuntimeError('Cooldown outside bounded task')
   while until>time.time():
    self.s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat(),wait_endpoint=path);self.save();time.sleep(min(25,max(.1,until-time.time())));self.guard()
   if step:
    if self.s['steps'].get(step,{}).get('status')in('submitting','accepted','uncertain'):raise RuntimeError('Deposit already attempted; never replay')
    self.s['steps'][step]=dict(status='submitting',body=body,params=params,submitted_at=stamp());self.s['wb_write_attempts']+=1;self.save()
   try:r=requests.request(method,'https://'+host+path,headers={'Authorization':self.wb.token},json=body,params=params,timeout=(10,70),allow_redirects=False)
   except requests.RequestException:
    if step:self.s['steps'][step]['status']='uncertain';self.save()
    raise RuntimeError('Network outcome uncertain; no repeated deposit')
   data=r.json()if r.content else{}
   raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=0
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or r.headers.get('X-Ratelimit-Remaining')=='0':self.db.put(key,dict(until=time.time()+max(3,delay)+5,basis='provider_header'))
   if r.status_code==429:
    if step:self.s['steps'][step]['status']='definite429';self.save()
    continue
   self.s.setdefault('observations',[]).append(dict(path=path,http=r.status_code,data=data,observed_at=stamp()))
   if step:self.s['steps'][step].update(status='accepted'if r.ok else'uncertain'if r.status_code>=500 else'rejected',response=data,accepted_at=stamp());self.save()
   if not r.ok:raise RuntimeError('WB HTTP'+str(r.status_code)+'; no deposit replay')
   return data
  raise RuntimeError('Bounded429retry exhausted')
 def budget(self):
  d=self.call('/api/advert/v2/budget','POST',{'advertIds':[42215512]})
  if len(d['adverts'])!=1 or d['adverts'][0]['advertId']!=42215512 or d['adverts'][0]['currency']!='RUB':raise ValueError('Budget identity/currency')
  v=d['adverts'][0]['total']
  if type(v)not in(int,float)or v<0:raise ValueError('Budget shape')
  return v
 def execute(self):
  self.guard();self.wb.identity()
  inv=self.call('/adv/v1/promotion/count');active={x['advertId']for g in inv['adverts']if g['status']==9 for x in g['advert_list']}
  if not any(x['advertId']==42215512 for g in inv['adverts'] if g['status'] in (9,11) for x in g['advert_list']):raise ValueError('Target not active/paused; no status writes')
  b=self.budget();wallet=self.call('/adv/v1/balance')
  self.s.update(before_budget=b,wallet_before=wallet);self.save()
  if not 0<=b<=2000:raise ValueError('Balance already above2000; inspect before additional funding')
  if wallet.get('currency')!='RUB'or wallet.get('net',0)<2000:raise ValueError('Insufficient native WB net wallet; no bank/fallback')
  self.s['planned']={'deposit':dict(path='/adv/v1/budget/deposit',body={'sum':2000,'type':1,'return':True},params={'id':42215512})};self.save()
  d=self.call('/adv/v1/budget/deposit','POST',{'sum':2000,'type':1,'return':True},{'id':42215512},'deposit')
  if not isinstance(d,dict)or type(d.get('total'))not in(int,float):raise ValueError('Deposit returned no usable total; no replay')
  if abs(d['total']-(b+2000))>10:raise ValueError('Returned total differs from2000deposit; no replay')
  self.s.update(status='awaiting_budget_readback',funded_rub=2000,deposit_response=d,funded_at=stamp());self.save()
  self.s['resume_after']=datetime.datetime.fromtimestamp(time.time()+905,datetime.timezone.utc).isoformat();self.save()
  time.sleep(905)
  after=self.budget()
  if not b+1900<=after<=b+2000:raise ValueError('Independent budget readback outside bounded spend tolerance; inspect without repeating deposit')
  self.s.update(status='verified_topup2000',after_budget=after,readback_at=stamp(),finished_at=stamp());self.save()
  self.db.put(ROOT+':verified_summary',dict(status=self.s['status'],campaign=42215512,funded_rub=2000,before_budget=b,after_budget=after,readback_at=self.s['readback_at'],other_campaign_writes=0,auto_topup_requests=0,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',fulfilled_at=stamp()))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution; no duplicate topup')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,RuntimeError,ValueError))else type(e).__name__);self.save()
  print(json.dumps({k:self.s.get(k)for k in('status','error','funded_rub','after_budget','readback_at')}))
if __name__=='__main__':Apply().run()
