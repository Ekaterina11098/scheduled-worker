"""Owner approved: remove018 only from two campaigns; deposit2000/1000 once; no other writes."""
import sys,json,time,copy,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from ip_apply_review6_20261206 import Apply as Prior,ALL19,project
from owner_ad_tests23 import stamp
ROOT='ip_agent:remove018_fund2:2026-12-12:v1';HOST='advert-api.wildberries.ru';NM=301009145;SKU='018-JuneBag-black';FUND={42215512:2000,42139004:1000};TARGETS=sorted(FUND)
APPROVAL=dict(status='approved',cabinet='token_2',png_sha256='9084625f733267b8c137615e0bae7b51bfa5ac4afdbef26880d542c929368689',remove_actions=[dict(kind='remove',campaign=c,nm=NM,sku=SKU)for c in TARGETS],funding=[dict(campaign=c,amount_rub=n,type=1)for c,n in sorted(FUND.items())],owner_instruction='Исключить018изобеихРК;пополнить42215512на2000и42139004на1000;сначалаактуальныеФБОибалансы;послеWBreadback;остальноенеменять;Telegram0',expires_at='2026-12-12T20:59:59+00:00',bid_changes=False,status_changes=False,prices=False,telegram=False,auto_topup=False)
def plans(before):
 expected=copy.deepcopy(before);groups=[];already=[]
 for c in TARGETS:
  x=before[str(c)];place='search'if c==42139004 else'recommendations'
  if x['status']not in(9,11)or x['currency']!='RUB'or x['settings']['paymentType']!='cpc'or x['settings']['placements']!=[place]:raise ValueError('Approved campaign configuration changed')
  if any(n['nmId']==NM for n in x['nms']):groups.append(dict(advert_id=c,nms=dict(add=[],delete=[NM])))
  else:already.append(c)
  expected[str(c)]['nms']=[n for n in x['nms']if n['nmId']!=NM]
  if not expected[str(c)]['nms']:raise ValueError('Cannot empty a campaign')
 return {'nms':groups},expected,already
class Apply(Prior):
 def __init__(self):
  super().__init__();self.deadline=time.time()+4*3600;self.s.update(funded_rub={},auto_topup_requests=0,bid_requests=0,status_requests=0,price_writes=0,other_campaign_writes=0)
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact018+funding approval changed/expired')
 def wait(self,path):
  key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest();until=float((self.db.get(key)or{}).get('until',0))
  if until>self.deadline:raise RuntimeError('Shared cooldown outside bounded execution')
  while until>time.time():self.s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat(),wait_endpoint=path);self.save();time.sleep(min(25,max(.1,until-time.time())));self.guard()
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/api/advert/v3/adverts'),('GET','/adv/v1/balance'),('POST','/api/advert/v2/budget')};writes={('PATCH','/adv/v0/auction/nms'),('POST','/adv/v1/budget/deposit')}
  if (method,path)not in(writes if step else reads):raise PermissionError('Endpoint boundary: no funding/start/status APIs')
  if step and dict(path=path,body=body,params=params)!=self.s['planned'][step]:raise PermissionError('Write scope mismatch')
  if step:
   if path=='/adv/v1/budget/deposit':
    if step not in('deposit_42215512','deposit_42139004')or params!={'id':int(step.split('_')[1])}or body!={'sum':FUND[params['id']],'type':1,'return':True}:raise PermissionError('Exact two approved deposit payloads only')
   elif step!='membership'or any(g['advert_id']not in TARGETS or g['nms']!={'add':[],'delete':[NM]}for g in body.get('nms',[])):raise PermissionError('Only018 removal from exact two RK')
  if path=='/api/advert/v2/budget'and body!={'advertIds':TARGETS}:raise PermissionError('Only exact2 budgets')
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
   interval={'/api/advert/v3/adverts':3605,'/api/advert/v2/budget':905,'/adv/v1/budget/deposit':725}.get(path)
   if interval:
    old=float((self.db.get(key)or{}).get('until',0));self.db.put(key,dict(until=max(old,time.time()+interval),basis='documented shared interval'))
   self.s.setdefault('observations',[]).append(dict(path=path,http=r.status_code,data=data,observed_at=stamp()));self.save()
   return data
  raise RuntimeError('Bounded429retries exhausted')
 def budgets(self,label):
  d=self.call('/api/advert/v2/budget','POST',{'advertIds':TARGETS});arr=d.get('adverts',[])
  if len(arr)!=2 or {a['advertId']for a in arr}!=set(TARGETS)or any(a['currency']!='RUB'or type(a['total'])not in(int,float)or a['total']<0 for a in arr):raise ValueError('Two-budget coverage/currency mismatch')
  values={str(a['advertId']):a['total']for a in arr};self.s[label]=dict(data=d,values=values,observed_at=stamp());self.save();return values
 def stock(self,label):
  st=self.read(label,'seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-12','end':'2026-12-12'},'pastPeriod':{'start':'2026-12-11','end':'2026-12-11'},'nmIds':[NM],'skipDeletedNm':False,'limit':1000,'offset':0})
  rows=st['data']['products']
  if len(rows)!=1 or rows[0]['product']['nmId']!=NM or rows[0]['product']['vendorCode'].casefold()!=SKU.casefold():raise ValueError('Exact018 stock identity changed')
  product=rows[0]['product']
  if product['stocks']['wb']!=0:raise ValueError('018 FBO no longer zero; no approved removals/funding executed')
  self.s[label+'_validated']=product;self.save();return product
 def execute(self):
  self.guard();self.wb.identity();inv=self.read('inventory',HOST,'/adv/v1/promotion/count');cat={x['advertId']:g['status']for g in inv['adverts']for x in g['advert_list']}
  if len(cat)!=inv['all']or sum(len(g['advert_list'])for g in inv['adverts'])!=inv['all']:raise ValueError('Full catalogue coverage')
  ids=sorted(set(ALL19)|{n for n,s in cat.items()if s==9});before=self.configs(ids);baseline_at=stamp();body,expected,already=plans(before)
  self.stock('preflight_stock');initial=self.budgets('initial_budgets');wallet=self.call('/adv/v1/balance')
  if wallet.get('currency')!='RUB'or wallet.get('net',0)<sum(FUND.values()):raise ValueError('Native WB net wallet insufficient; no bank/fallback')
  if any(initial[str(c)]>({42215512:1300,42139004:600}[c])for c in TARGETS):raise ValueError('Target already funded above proposal reserve; inspect without duplicate deposits')
  if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or time.time()-datetime.datetime.fromisoformat(self.s['preflight_stock']['observed_at']).timestamp()>1800:raise ValueError('Preflight aged')
  self.s.update(before=before,before_at=baseline_at,expected=expected,already_absent=already,wallet_before=wallet,planned={});self.save()
  if body['nms']:
   self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=body,params=None);self.save();receipt=self.call('/adv/v0/auction/nms','PATCH',body,step='membership');got={r['advert_id']:r['nms']for r in receipt.get('nms',[])}
   if set(got)!={r['advert_id']for r in body['nms']}or any(got[r['advert_id']]['added']!=[]or got[r['advert_id']]['deleted']!=[NM]for r in body['nms']):raise ValueError('Membership receipt mismatch; never replay')
  for i,c in enumerate([42215512,42139004]):
   self.wait('/adv/v1/budget/deposit')
   values=initial if i==0 and time.time()-datetime.datetime.fromisoformat(self.s['initial_budgets']['observed_at']).timestamp()<300 else self.budgets('before_deposit_'+str(c))
   wallet=self.call('/adv/v1/balance')if i else wallet
   if wallet.get('currency')!='RUB'or wallet.get('net',0)<FUND[c]:raise ValueError('Native WB net wallet no longer sufficient; no repeated funding')
   step='deposit_'+str(c);payload={'sum':FUND[c],'type':1,'return':True};params={'id':c};self.s['planned'][step]=dict(path='/adv/v1/budget/deposit',body=payload,params=params);self.s.setdefault('deposit_before',{})[str(c)]=dict(balance=values[str(c)],observed_at=stamp());self.save()
   r=self.call('/adv/v1/budget/deposit','POST',payload,params,step)
   if type(r.get('total'))not in(int,float)or not values[str(c)]+FUND[c]-100<=r['total']<=values[str(c)]+FUND[c]+1:raise ValueError('Deposit total mismatch; never repeat accepted/unknown funding')
   self.s['funded_rub'][str(c)]=FUND[c];self.s.setdefault('deposit_totals',{})[str(c)]=r['total'];self.save()
  self.s['status']='awaiting_final_WB_readback';self.save();after=self.configs(ids);diff=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,config_readback_at=stamp(),unexpected_differences=diff);self.save()
  if diff:raise ValueError('Configuration readback drift; no automatic recovery')
  budgets=self.budgets('final_budgets')
  for c in TARGETS:
   receipt=self.s['deposit_totals'][str(c)]
   if not receipt-300<=budgets[str(c)]<=receipt+1:raise ValueError('Independent budget readback outside spend tolerance; inspect without repeating deposit')
  self.s.update(status='verified_removed2_funded3000',readback_at=stamp(),finished_at=stamp());self.save()
  self.db.put(ROOT+':verified_summary',dict(status=self.s['status'],remove_actions=APPROVAL['remove_actions'],funded_rub=self.s['funded_rub'],budget_readback=self.s['final_budgets'],config_readback_at=self.s['config_readback_at'],readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],bids_changed=False,status_changes=False,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']));self.db.put(ROOT+':reporting-approval',dict(actions=APPROVAL['remove_actions'],reporting_only=True,wb_authority=False,funding_already_verified=self.s['funded_rub']))
  reg=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in reg.get('records',[])):reg.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',reg)
  for a in APPROVAL['remove_actions']:
   h=hashlib.sha256(json.dumps({k:a.get(k)for k in('campaign','nm','kind','placement','stored_bid_minor','target_bid_minor')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest();self.db.put('advertising:ip:action-once:v1:'+h,dict(status='verified',execution_key=ROOT+':execution',readback_at=self.s['readback_at']))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution retained; do not replay deposits or membership')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__);self.save()
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','funded_rub','readback_at')}))
if __name__=='__main__':Apply().run()

