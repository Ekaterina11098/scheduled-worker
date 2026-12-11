"""Exactly eleven owner-approved PNG actions; no funding, prices, Telegram, restarts or rollback."""
import sys,json,time,datetime,copy,hashlib,requests
sys.path.insert(0,'scripts')
from ip_bag_growth3_20261207 import Apply as Prior
from ip_apply_review6_20261206 import ALL19,project
from owner_ad_tests23 import stamp
ROOT='ip_agent:apply11_png:2026-12-11:v1';HOST='advert-api.wildberries.ru';SOURCE='ip_agent:remove684_search:2026-12-11:v1:execution'
ACTIONS=json.loads("[{\"kind\":\"pause\",\"campaign\":41519741,\"nm\":299369077,\"sku\":\"119-NoelBag-darkblack\",\"placement\":\"search\"},{\"kind\":\"remove\",\"campaign\":42197457,\"nm\":348524388,\"sku\":\"267-AmiraBag-beige\",\"placement\":\"recommendations\"},{\"kind\":\"remove\",\"campaign\":42197457,\"nm\":321911683,\"sku\":\"021-AdeleBag-brown\",\"placement\":\"recommendations\"},{\"kind\":\"remove\",\"campaign\":42197457,\"nm\":430384830,\"sku\":\"456-NoelBag-pink\",\"placement\":\"recommendations\"},{\"kind\":\"raise_bid\",\"campaign\":42197035,\"nm\":1007948812,\"sku\":\"61-NoelBag-beige\",\"placement\":\"recommendations\",\"stored_bid_minor\":309,\"target_bid_minor\":324,\"research_test\":true},{\"kind\":\"raise_bid\",\"campaign\":42215512,\"nm\":321079658,\"sku\":\"204-GiselleBag-brown\",\"placement\":\"recommendations\",\"stored_bid_minor\":295,\"target_bid_minor\":309,\"research_test\":true},{\"kind\":\"raise_bid\",\"campaign\":42215512,\"nm\":808831159,\"sku\":\"631-MadisonBag-green\",\"placement\":\"recommendations\",\"stored_bid_minor\":295,\"target_bid_minor\":309,\"research_test\":true},{\"kind\":\"add\",\"campaign\":42215512,\"nm\":1123677454,\"sku\":\"685-CelineaBag-black\",\"placement\":\"recommendations\",\"target_bid_minor\":295,\"research_test\":true},{\"kind\":\"add\",\"campaign\":42215512,\"nm\":320251605,\"sku\":\"143-ReginaBag-black\",\"placement\":\"recommendations\",\"target_bid_minor\":295,\"research_test\":true},{\"kind\":\"add\",\"campaign\":42197035,\"nm\":741005450,\"sku\":\"594-NoelBag-green\",\"placement\":\"recommendations\",\"target_bid_minor\":295,\"research_test\":true},{\"kind\":\"add\",\"campaign\":42197457,\"nm\":256216850,\"sku\":\"022-AlessiaBag-grey\",\"placement\":\"recommendations\",\"target_bid_minor\":295,\"research_test\":true}]")
APPROVAL=dict(status='approved',cabinet='token_2',png_sha256='347babb284d0b596060d5c8fc5d1d74b5134b80ef3f9ec22a53c4e2fa8ed6805',actions=ACTIONS,owner_instruction='Делай все11действийизPNG;проверитьбюджетыдатьрекомендациибезпополнения',expires_at='2026-12-11T20:59:59+00:00',funding=False,prices=False,telegram=False,other_changes=False)
NAMES={a['nm']:a['sku']for a in ACTIONS};GROW=[a for a in ACTIONS if a['kind']in('add','raise_bid')];ADDS={a['nm']:a['campaign']for a in ACTIONS if a['kind']=='add'}
def plans(before):
 expected=copy.deepcopy(before);groups={};already=[]
 for a in ACTIONS:
  cid=str(a['campaign']);c=before[cid];ec=expected[cid];n=next((x for x in c['nms']if x['nmId']==a['nm']),None)
  if a['kind']=='pause':
   if c['status']not in(9,11)or {x['nmId']for x in c['nms']}!={a['nm']}:raise ValueError('Single-clutch pause scope drift')
   ec['status']=11
   if c['status']==11:already.append(a)
  elif a['kind']=='remove':
   if n is not None:groups.setdefault(a['campaign'],dict(add=[],delete=[]))['delete'].append(a['nm'])
   else:already.append(a)
   ec['nms']=[x for x in ec['nms']if x['nmId']!=a['nm']]
  elif a['kind']=='add':
   if n is not None:
    if n['bids']!=[dict(type='recommendations',value=a['target_bid_minor'])]:raise ValueError('Existing addition differs')
    already.append(a)
   else:
    groups.setdefault(a['campaign'],dict(add=[],delete=[]))['add'].append(a['nm'])
    subject=copy.deepcopy(next(x for x in c['nms']if x['subject']['id']==50)['subject'])
    ec['nms'].append(dict(nmId=a['nm'],subject=subject,bids=[dict(type='recommendations',value=a['target_bid_minor'])]))
  elif a['kind']=='raise_bid':
   if n is None or n['bids']not in([dict(type='recommendations',value=a['stored_bid_minor'])],[dict(type='recommendations',value=a['target_bid_minor'])]):raise ValueError('Approved old/target bid drift')
   if n['bids'][0]['value']==a['target_bid_minor']:already.append(a)
   next(x for x in ec['nms']if x['nmId']==a['nm'])['bids']=[dict(type='recommendations',value=a['target_bid_minor'])]
 for c in expected.values():
  if len(c['nms'])>50:raise ValueError('Capacity exceeded')
 return {'nms':[dict(advert_id=c,nms=dict(add=sorted(v['add']),delete=sorted(v['delete'])))for c,v in sorted(groups.items())]},expected,already
def remaining(current,expected,before):
 target=copy.deepcopy(current);groups={}
 for a in GROW:
  cid=str(a['campaign']);n=next((x for x in current[cid]['nms']if x['nmId']==a['nm']),None)
  if n is None:raise ValueError('Membership not confirmed; never replay additions')
  if len(n['bids'])!=1 or n['bids'][0]['type']!='recommendations':raise ValueError('Addition placement drift')
  if a['kind']=='raise_bid'and n['bids'][0]['value']not in(a['stored_bid_minor'],a['target_bid_minor']):raise ValueError('Raise old/target drift')
  if n['bids']!=[dict(type='recommendations',value=a['target_bid_minor'])]:groups.setdefault(a['campaign'],[]).append(dict(nm_id=a['nm'],placement='recommendations',bid_kopecks=a['target_bid_minor']))
  next(x for x in target[cid]['nms']if x['nmId']==a['nm'])['bids']=[dict(type='recommendations',value=a['target_bid_minor'])]
 if set(target)!=set(expected)or any(project(target[k])!=project(expected[k])for k in expected):raise ValueError('Unapproved interim drift')
 return {'bids':[dict(advert_id=c,nm_bids=v)for c,v in sorted(groups.items())]}
class Apply(Prior):
 def __init__(self):
  super().__init__();self.deadline=time.time()+5*3600;self.wb.READS=set(self.wb.READS)|{('POST',HOST,'/api/advert/v2/budget')};self.s.update(funding_writes=0,price_writes=0,pause_requests=0)
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact eleven-action approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  reads={('GET','/api/advert/v3/adverts'),('POST','/api/advert/v2/budget')};writes={('PATCH','/adv/v0/auction/nms'),('PATCH','/api/advert/v1/bids'),('GET','/adv/v0/pause')}
  if (method,path)not in(writes if step else reads):raise PermissionError('Endpoint boundary: no funding/start/status APIs')
  if step and dict(path=path,body=body,params=params)!=self.s['planned'][step]:raise PermissionError('Write scope mismatch')
  if step=='pause'and params!={'id':41519741}:raise PermissionError('Pause only41519741')
  if not step and path=='/api/advert/v2/budget'and (body!={'advertIds':sorted(map(int,self.s['after']))}):raise PermissionError('Exact19 budget read only')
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
   if path in('/api/advert/v3/adverts','/api/advert/v2/budget'):
    old=float((self.db.get(key)or{}).get('until',0));self.db.put(key,dict(until=max(old,time.time()+(3605 if path=='/api/advert/v3/adverts' else 905)),basis='documented shared interval'))
   return data
  raise RuntimeError('Bounded429retries exhausted')
 def budget_read(self,ids):
  value=self.call('/api/advert/v2/budget','POST',{'advertIds':sorted(ids)})
  arr=value.get('adverts',[])
  if {x['advertId']for x in arr}!=set(ids)or len(arr)!=len(ids)or any(x['currency']!='RUB'or type(x['total'])not in(int,float)for x in arr):raise ValueError('Budget read coverage/currency')
  self.s.update(budget_readback=dict(data=value,observed_at=stamp()),budget_read_requests=self.s.get('budget_read_requests',0)+1);self.save()
 def fresh(self,label,only_growth=False):
  names={a['nm']:a['sku']for a in GROW}if only_growth else NAMES
  st=self.read(label+'_stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-11','end':'2026-12-11'},'pastPeriod':{'start':'2026-12-10','end':'2026-12-10'},'nmIds':sorted(names),'skipDeletedNm':False,'limit':1000,'offset':0})
  stock={p['product']['nmId']:p['product']for p in st['data']['products']}
  if set(stock)!=set(names)or any(stock[n]['vendorCode'].casefold()!=names[n].casefold()for n in names):raise ValueError('Exact SKU stock identity/coverage')
  if any(stock[a['nm']]['stocks']['wb']<=0 or stock[a['nm']]['subjectId']!=50 for a in GROW):raise ValueError('Growth FBO/category changed')
  if not only_growth and any(stock[a['nm']]['stocks']['wb']!=0 for a in ACTIONS if a['kind']in('pause','remove')):raise ValueError('Approved zero-FBO restriction no longer applies')
  pr=self.read(label+'_prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':sorted({a['nm']for a in GROW})});ps={p['nmID']:p for p in pr['data']['listGoods']}
  basis=self.db.get(ROOT+':economics-basis')or{}
  if set(map(int,basis))!={a['nm']for a in GROW}or set(ps)!={a['nm']for a in GROW}:raise ValueError('Economics/price coverage')
  econ={}
  for a in GROW:
   n=a['nm'];p=ps[n];e=basis[str(n)]
   if e['sku']!=a['sku']or p['currencyIsoCode4217']!='RUB'or p['vendorCode'].casefold()!=a['sku'].casefold():raise ValueError('Price identity/currency')
   price=min(z.get('clubDiscountedPrice')if z.get('clubDiscountedPrice')is not None else z['discountedPrice']for z in p['sizes']);res=price*.335-e['cost']-2*e['log']-e['storage']
   if res<=0:raise ValueError('Conditional5% scenario no longer supports approved growth')
   econ[str(n)]=dict(price=price,fbo=stock[n]['stocks']['wb'],conditional_after5=round(res,2),not_expected_profit=True)
  self.s[label+'_validated']=dict(stock=stock,economics=econ);self.save();return stock
 def execute(self):
  self.guard();self.wb.identity();inv=self.read('inventory',HOST,'/adv/v1/promotion/count');catalog={x['advertId']:g['status']for g in inv['adverts']for x in g['advert_list']}
  if len(catalog)!=inv['all']or sum(len(g['advert_list'])for g in inv['adverts'])!=inv['all']:raise ValueError('Catalog coverage')
  ids=sorted(set(ALL19)|{n for n,s in catalog.items()if s==9});src=self.db.get(SOURCE)or{};age=time.time()-datetime.datetime.fromisoformat(src['readback_at']).timestamp()if src.get('readback_at')else 999999
  if src.get('status')=='verified_removed684'and 0<=age<3300 and set(map(int,src['after']))==set(ids):before=src['after'];baseline_at=src['readback_at'];self.s['baseline_reused_from']=SOURCE
  else:before=self.configs(ids);baseline_at=stamp()
  if {int(k)for k,c in before.items()if c['status']==9}!={n for n,s in catalog.items()if s==9}:raise ValueError('Baseline/catalog active drift')
  for cid in(42197035,42197457,42215512):
   c=before[str(cid)]
   if c['status']!=9 or c['currency']!='RUB'or c['settings']['paymentType']!='cpc'or c['settings']['placements']!=['recommendations']:raise ValueError('Approved growth placement/status changed')
  for n,dest in ADDS.items():
   if any(int(cid)!=dest and c['status']==9 and any(z['nmId']==n for z in c['nms'])for cid,c in before.items()):raise ValueError('Candidate active elsewhere')
  q=self.read('minimum_bags',HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':42197035,'nm_ids':[1007948812],'payment_type':'cpc','placement_types':['recommendation']});vals=[b['value']for r in q.get('bids',[])if r['nm_id']==1007948812 for b in r['bids']if b['type']=='recommendation'and b['currency']=='RUB']
  if len(vals)!=1 or not 0<vals[0]<=295:raise ValueError('Current category minimum exceeds approved additions')
  stock=self.fresh('preflight');membership,expected,already=plans(before)
  if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or any(time.time()-datetime.datetime.fromisoformat(self.s[k]['observed_at']).timestamp()>1800 for k in('preflight_stock','preflight_prices')):raise ValueError('Preflight aged')
  self.s.update(before=before,before_at=baseline_at,expected=expected,already_at_target=already,planned={});self.save()
  if before['41519741']['status']==9:
   self.s['planned']['pause']=dict(path='/adv/v0/pause',body=None,params={'id':41519741});self.save();self.call('/adv/v0/pause',params={'id':41519741},step='pause');self.s['pause_requests']=1;self.save()
  if membership['nms']:
   self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=membership,params=None);self.save();v=self.call('/adv/v0/auction/nms','PATCH',membership,step='membership')
   got={z['advert_id']:z['nms']for z in v.get('nms',[])}
   if set(got)!={z['advert_id']for z in membership['nms']}:raise ValueError('Membership receipt coverage; never replay')
   for z in membership['nms']:
    if set(got[z['advert_id']]['added'])!=set(z['nms']['add'])or set(got[z['advert_id']]['deleted'])!=set(z['nms']['delete']):raise ValueError('Membership receipt mismatch; never replay')
  self.s['status']='awaiting_membership_readback';self.save();current=self.configs(ids);bids=remaining(current,expected,before);self.s.update(membership_readback=current,membership_readback_at=stamp(),membership_replays=0);self.save()
  if bids['bids']:
   self.fresh('before_bids',True)
   if time.time()-datetime.datetime.fromisoformat(self.s['minimum_bags']['observed_at']).timestamp()>7200:raise ValueError('Minimum expired; do not broaden writes')
   self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=bids,params=None);self.save();self.call('/api/advert/v1/bids','PATCH',bids,step='bids');self.s['status']='awaiting_final_readback';self.save();after=self.configs(ids)
  else:after=current
  differences=[k for k in expected if project(expected[k])!=project(after[k])];self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all11'if not differences else'attention');self.save()
  if differences:raise ValueError('Final readback differs; no automatic recovery')
  self.db.put(ROOT+':verified_summary',dict(status='verified_all11',actions=ACTIONS,readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],funding_writes=0,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']));self.db.put(ROOT+':reporting-approval',dict(actions=ACTIONS,reporting_only=True,wb_authority=False))
  reg=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in reg.get('records',[])):reg.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',reg)
  for a in ACTIONS:
   h=hashlib.sha256(json.dumps({k:a.get(k)for k in('campaign','nm','kind','placement','stored_bid_minor','target_bid_minor')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest();self.db.put('advertising:ip:action-once:v1:'+h,dict(status='verified',execution_key=ROOT+':execution',readback_at=self.s['readback_at']))
  try:self.budget_read(ids)
  except Exception as e:self.s['budget_read_error']=str(e)if isinstance(e,(ValueError,RuntimeError,PermissionError))else type(e).__name__;self.save()
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution retained; do not replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,RuntimeError,ValueError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','readback_at','budget_read_error')}))
if __name__=='__main__':Apply().run()

