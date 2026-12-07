"""Owner-approved27to5 search restart,1000RUB once; no other campaign/price/Telegram changes."""
import sys,json,time,datetime,copy,hashlib,requests
sys.path.insert(0,'scripts')
from ip_bag_growth3_20261207 import Apply as Prior
from ip_apply_review6_20261206 import ALL19,project
from owner_ad_tests23 import stamp
ROOT='ip_agent:search5_restart:2026-12-07:v1';SOURCE='ip_agent:bag_growth3:2026-12-07:v1:execution';HOST='advert-api.wildberries.ru';CID=42139004
MEMBERS=[190450223,190450224,190450230,219632660,240435457,255197642,256223337,260171371,264714756,264715239,278356581,301009145,310020426,310037933,318353598,321001513,323132430,432477169,437649120,437650056,783874783,809062616,876583373,1007948810,1007948811,1123677453,1123677454]
NAMES={301009145:'018-JuneBag-black',1123677453:'684-CelineaBag-grey',432477169:'449-AngelaBag-chocolate',437649120:'513-BonnieBag-cream',437650056:'514-AliciaBag-crem'}
KEEP=sorted(NAMES);REMOVE=sorted(set(MEMBERS)-set(KEEP))
APPROVAL=dict(status='approved',cabinet='token_2',campaign=CID,png_sha256='0632f569b2d3cb7e338393965be1d37194474b3116c61463661270e78c443a4f',members_before=MEMBERS,members_after=KEEP,remove_only_from_target=REMOVE,target_bid_minor=295,placement='search',payment='cpc',deposit_rub=1000,deposit_type=1,start=True,auto_topup=False,other_campaigns=False,prices=False,telegram=False,leave_paused=39410834,owner_instruction='Делай: согласованный PNG по2приостановленным;42139004тест5товаровпо2.95RUB/CPC,пополнить1000,перезапустить;39410834оставитьнапаузе',expires_at='2026-12-07T20:59:59+00:00')
def planned_membership(before):
 c=before[str(CID)]
 if c['status']!=11 or c['currency']!='RUB'or c['settings']['placements']!=['search']or c['settings']['paymentType']!='cpc':raise ValueError('Target not exact paused searchCPC/RUB')
 if {x['nmId']for x in c['nms']}!=set(MEMBERS):raise ValueError('Approved27member baseline changed; no expanded removals')
 if before['39410834']['status']!=11:raise ValueError('39410834 no longer paused; no status writes outside target')
 for n in c['nms']:
  if n['nmId']in KEEP and (n['subject']['id']!=50 or n['bids']!=[dict(type='search',value=295)]):raise ValueError('Approved retained bid/category changed')
 expected=copy.deepcopy(before);expected[str(CID)]['nms']=[x for x in c['nms']if x['nmId']in KEEP]
 return {'nms':[dict(advert_id=CID,nms=dict(add=[],delete=REMOVE))]},expected
BASIS_SHA='19db60f6a91abbe69a68617f5cd41c605ed594f62680a6f10c5e0c92eb5d8787'
def economics_check(prices,stock,basis):
 if set(prices)!=set(KEEP)or set(stock)!=set(KEEP):raise ValueError('Five-product coverage')
 economics={}
 for key,entry in basis.items():
  n=int(key);cost=entry['cost'];log=entry['log'];storage=entry['storage']
  p=prices[n];s=stock[n]
  if p['currencyIsoCode4217']!='RUB'or p['vendorCode'].casefold()!=NAMES[n].casefold()or s['vendorCode'].casefold()!=NAMES[n].casefold()or s['subjectId']!=50 or s['stocks']['wb']<=0:raise ValueError('Identity/category/positiveFBO changed')
  price=min(z.get('clubDiscountedPrice',z['discountedPrice'])for z in p['sizes']);res=price*.335-cost-2*log-storage
  if res<=0:raise ValueError('Conditional5% scenario no longer supports test')
  economics[str(n)]=dict(price=price,fbo=s['stocks']['wb'],conditional_after_ads=round(res,2),not_expected_profit=True)
 return economics
class Apply(Prior):
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact search5 approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/api/advert/v3/adverts'),('GET','/adv/v1/balance'),('POST','/api/advert/v2/budget')}
  if step:
   exact={'membership':('/adv/v0/auction/nms','PATCH',{'nms':[dict(advert_id=CID,nms=dict(add=[],delete=REMOVE))]},None),'deposit':('/adv/v1/budget/deposit','POST',{'sum':1000,'type':1,'return':True},{'id':CID}),'start':('/adv/v0/start','GET',None,{'id':CID})}
   if step not in exact or (path,method,body,params)!=exact[step]or self.s['planned'].get(step)!=dict(path=path,body=body,params=params):raise PermissionError('Exact target membership/funding/start only')
  elif(method,path)not in reads:raise PermissionError('Read boundary')
  if path=='/api/advert/v2/budget'and body!={'advertIds':[CID]}:raise PermissionError('Only target budget read')
  data=self.native_call(path,method,body,params,step)
  if path=='/api/advert/v3/adverts':
   key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest();old=float((self.db.get(key)or{}).get('until',0));self.db.put(key,dict(until=max(old,time.time()+3605),basis='documented shared V3 interval'))
  return data
 def native_call(self,path,method,body,params,step):
  key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest()
  for attempt in range(3):
   self.guard();until=float((self.db.get(key)or{}).get('until',0))
   if until>self.deadline:raise RuntimeError('Cooldown outside bounded task')
   while until>time.time():
    self.s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat(),wait_endpoint=path);self.save();time.sleep(min(25,max(.1,until-time.time())));self.guard()
   if step:
    if self.s['steps'].get(step,{}).get('status')in('submitting','accepted','uncertain'):raise RuntimeError('Write already attempted; never replay')
    self.s['steps'][step]=dict(status='submitting',path=path,body=body,params=params,submitted_at=stamp());self.s['wb_write_attempts']+=1
    if step=='deposit':self.s['budget_requests']+=1
    self.save()
   try:r=requests.request(method,'https://'+HOST+path,headers={'Authorization':self.wb.token},json=body,params=params,timeout=(10,70),allow_redirects=False)
   except requests.RequestException:
    if step:self.s['steps'][step]['status']='uncertain';self.save()
    raise RuntimeError('Network outcome uncertain; never repeat write')
   try:data=r.json()if r.content else{}
   except ValueError:data={'plain_text':r.text[:1000]}if path=='/adv/v0/start'else{'unparseable':True}
   raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=0
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or r.headers.get('X-Ratelimit-Remaining')=='0':self.db.put(key,dict(until=time.time()+max(3,delay)+5,basis='provider_header'))
   if r.status_code==429:
    if step:self.s['steps'][step].update(status='definite429',http=429)
    self.save();continue
   self.s.setdefault('observations',[]).append(dict(path=path,http=r.status_code,data=data,observed_at=stamp()))
   valid=r.ok and not(isinstance(data,dict)and data.get('unparseable'))
   if step:self.s['steps'][step].update(status='accepted'if valid else'uncertain'if r.status_code>=500 or r.ok else'rejected',response=data,http=r.status_code,accepted_at=stamp());self.save()
   if not valid:raise RuntimeError('WB HTTP'+str(r.status_code)+'; no write replay')
   return data
  raise RuntimeError('Bounded429retry exhausted')
 def budget(self,label):
  d=self.call('/api/advert/v2/budget','POST',{'advertIds':[CID]})
  if len(d['adverts'])!=1 or d['adverts'][0]['advertId']!=CID or d['adverts'][0]['currency']!='RUB':raise ValueError('Budget identity/currency')
  v=d['adverts'][0]['total']
  if type(v)not in(int,float)or v<0:raise ValueError('Budget shape')
  self.s[label]=dict(value=v,observed_at=stamp());self.save();return v
 def fresh_products(self,label):
  pr=self.read(label+'_prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':KEEP})
  st=self.read(label+'_stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-07','end':'2026-12-07'},'pastPeriod':{'start':'2026-12-06','end':'2026-12-06'},'nmIds':KEEP,'skipDeletedNm':False,'limit':1000,'offset':0})
  prices={p['nmID']:p for p in pr['data']['listGoods']};stock={p['product']['nmId']:p['product']for p in st['data']['products']}
  self.s[label+'_economics']=economics_check(prices,stock,self.basis);self.save()
 def freshness(self,baseline_at,label):
  if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or any(time.time()-datetime.datetime.fromisoformat(self.s[label+k]['observed_at']).timestamp()>1800 for k in ('_prices','_stock')):raise ValueError('Preflight aged; no expanded/repeated writes')
 def execute(self):
  self.guard();self.wb.identity();self.basis=self.db.get(ROOT+':economics-basis')or{}
  if hashlib.sha256(json.dumps(self.basis,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()!=BASIS_SHA or set(map(int,self.basis))!=set(KEEP):raise ValueError('Private economics basis mismatch')
  src=self.db.get(SOURCE)or{}
  if src.get('status')!='verified_all3'or src.get('unexpected_differences')!=[]:raise ValueError('Verified baseline source missing')
  before=src['after'];baseline_at=src['readback_at'];ids=sorted(map(int,before))
  inv=self.read('inventory',HOST,'/adv/v1/promotion/count');catalog={x['advertId']:g['status']for g in inv['adverts']for x in g['advert_list']}
  if len(catalog)!=inv['all']or sum(len(g['advert_list'])for g in inv['adverts'])!=inv['all']:raise ValueError('Catalogue coverage')
  if not 0<=time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()<3300 or any(catalog.get(int(k))!=c['status']for k,c in before.items())or any(n not in ids for n,s in catalog.items()if s==9):
   ids=sorted(set(ids)|{n for n,s in catalog.items()if s==9});before=self.configs(ids);baseline_at=stamp()
  else:self.s['baseline_reused_from']=SOURCE;self.s['baseline_reused_at']=baseline_at
  membership,expected=planned_membership(before)
  self.s.update(before=before,before_at=baseline_at,planned={},expected_membership=expected);self.save()
  if not 0<=self.budget('budget_initial')<=2:raise ValueError('Observed zero budget changed; no duplicate funding')
  q=self.read('minimum_search',HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':CID,'nm_ids':[301009145],'payment_type':'cpc','placement_types':['search']})
  vals=[b['value']for row in q.get('bids',[])if row['nm_id']==301009145 for b in row['bids']if b['type']=='search'and b['currency']=='RUB']
  if len(vals)!=1 or not 0<vals[0]<=295:raise ValueError('Search category minimum exceeds approved295')
  self.fresh_products('preflight');self.freshness(baseline_at,'preflight')
  self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=membership,params=None);self.save()
  receipt=self.call('/adv/v0/auction/nms','PATCH',membership,step='membership')
  rr=receipt.get('nms',[])
  if len(rr)!=1 or rr[0]['advert_id']!=CID or rr[0]['nms']['added']!=[]or set(rr[0]['nms']['deleted'])!=set(REMOVE):raise ValueError('Membership receipt mismatch; never replay')
  self.s['status']='awaiting_membership_readback';self.save();mid=self.configs(ids);mid_at=stamp()
  if any(project(mid[k])!=project(expected[k])for k in expected):raise ValueError('Membership/other campaign readback mismatch; no funding/start')
  self.s.update(membership_verified=True,membership_readback=mid,membership_readback_at=mid_at);self.save()
  # Never fund/start the unverified27-member composition. Refresh five FBO/prices after provider wait.
  self.fresh_products('before_start');self.freshness(mid_at,'before_start')
  if time.time()-datetime.datetime.fromisoformat(self.s['minimum_search']['observed_at']).timestamp()>7200:raise ValueError('Search quote expired')
  b=self.budget('budget_before_deposit')
  if not 0<=b<=2:raise ValueError('Balance changed before funding; no duplicate deposit')
  wallet=self.call('/adv/v1/balance');self.s['wallet_before']=wallet;self.save()
  if wallet.get('currency')!='RUB'or wallet.get('net',0)<1000:raise ValueError('Insufficient native WB net wallet; no bank/fallback')
  dep={'sum':1000,'type':1,'return':True};self.s['planned']['deposit']=dict(path='/adv/v1/budget/deposit',body=dep,params={'id':CID});self.save()
  r=self.call('/adv/v1/budget/deposit','POST',dep,{'id':CID},'deposit')
  if not isinstance(r,dict)or type(r.get('total'))not in(int,float)or r['total']!=b+1000:raise ValueError('Deposit receipt differs; no deposit replay/start')
  self.s.update(funded_rub=1000,funded_at=stamp(),deposit_response=r,status='awaiting_budget_readback');self.save()
  observed=self.budget('budget_after_deposit')
  if observed!=b+1000:raise ValueError('Paused budget independent readback mismatch; no repeated funding/start')
  self.freshness(mid_at,'before_start')
  self.s['planned']['start']=dict(path='/adv/v0/start',body=None,params={'id':CID});self.save();self.call('/adv/v0/start',params={'id':CID},step='start')
  expected[str(CID)]['status']=9;self.s.update(status='awaiting_final_readback',expected=expected,start_accepted_at=stamp());self.save()
  after=self.configs(ids);differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_active5_funded1000'if not differences else'attention',other_campaign_writes=0,auto_topup_requests=0,bid_requests=0);self.save()
  if differences:raise ValueError('Final readback differs; no automatic recovery')
  self.db.put(ROOT+':verified_summary',dict(status=self.s['status'],campaign=CID,members=KEEP,bid_minor=295,placement='search',funded_rub=1000,budget_verified_at=self.s['budget_after_deposit']['observed_at'],readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],other_campaign_writes=0,auto_topup=False,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  actions=[dict(kind='remove',campaign=CID,nm=n,reason='approved_five_SKU_test_scope_not_proven_unprofitable')for n in REMOVE]+[dict(kind='restart',campaign=CID,members=KEEP,placement='search',target_bid_minor=295)]
  self.db.put(ROOT+':reporting-approval',dict(actions=actions,reporting_only=True,wb_authority=False))
  reg=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in reg.get('records',[])):
   reg.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',reg)
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution retained; do not replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','funded_rub','wb_write_attempts','readback_at')}))
if __name__=='__main__':Apply().run()