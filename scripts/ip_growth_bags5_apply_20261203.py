"""Owner approved four bag additions and clutch raise only. No funding/status/umbrella/belt writes."""
import copy,time,json,datetime,hashlib
from ip_apply_png7_20261202 import Runner as Base,project
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:growth_bags5:2026-12-03:v1';PREV='ip_agent:apply_png7:2026-12-02:v1';HOST='advert-api.wildberries.ru'
ITEMS=[dict(nm=366129708,sku='158-BonnieBag-brown',cost=1361.572685185185,logistics=400,storage3=111.84),dict(nm=347592716,sku='597-NoelBag-zbeige',cost=850.0009336609337,logistics=171,storage3=14.61),dict(nm=310032166,sku='024-SilviaBag-gray',cost=668.42171875,logistics=136,storage3=6.45),dict(nm=876583370,sku='669-NoelBag-blue',cost=850.001321585903,logistics=150,storage3=5.49)]
ADD=[x['nm']for x in ITEMS]
APPROVAL=dict(status='approved',cabinet='token_2',items=ITEMS,add_campaign=42215760,placement='recommendations',target_bid_minor=295,raise_bid=dict(campaign=41519741,nm=299369077,sku='119-NoelBag-darkblack',placement='search',old=155,target=163),umbrella_deferred=True,belt_change=False,funding=False,status_changes=False,telegram=False,owner_instruction='зонт пока не рекламируем, оставим в резерве, а по сумкам делай',expires_at='2026-12-03T20:59:59+00:00')
def bid_body():return {'bids':[{'advert_id':41519741,'nm_bids':[{'nm_id':299369077,'placement':'search','bid_kopecks':163}]},{'advert_id':42215760,'nm_bids':[{'nm_id':n,'placement':'recommendations','bid_kopecks':295}for n in ADD]}]}
def validate(before):
 c=before['42215760'];q=before['41519741'];n=next((x for x in q['nms']if x['nmId']==299369077),None)
 if c['status']!=9 or c['currency']!='RUB' or c['settings']['paymentType']!='cpc' or c['settings']['placements']!=['recommendations'] or len(c['nms'])!=24 or len(c['nms'])+len(ADD)>50:raise ValueError('Destination baseline/capacity changed')
 if q['status']!=9 or q['currency']!='RUB' or q['settings']['paymentType']!='cpc' or q['settings']['placements']!=['search'] or not n or n['bids']!=[{'type':'search','value':155}]:raise ValueError('Clutch baseline changed')
 if set(ADD)&{x['nmId']for c in before.values()if c['status']==9 for x in c['nms']}:raise ValueError('Candidate already active; no duplicate additions')
 if not c['restrictions'].get('canChangeNms',c['restrictions'].get('can_change_nms',True)):raise ValueError('Membership cannot change')
class Apply(Base):
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600
  self.wb.READS=set(self.wb.READS)|{('POST',HOST,'/api/advert/v1/bids/min'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')}
  self.s=dict(status='preflight',steps={},wb_write_attempts=0,budget_requests=0,telegram_sends=0,started_at=stamp())
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact bags-only approval changed/expired')
 def save(self):self.db.put(ROOT+':execution',self.s)
 def call(self,path,method='GET',body=None,params=None,step=None):
  if (method,path)not in (('GET','/api/advert/v3/adverts'),('PATCH','/adv/v0/auction/nms'),('PATCH','/api/advert/v1/bids')):raise PermissionError('No funding/start/archive/umbrella/belt endpoints')
  exact={'membership':{'nms':[{'advert_id':42215760,'nms':{'add':ADD,'delete':[]}}]},'bids':bid_body()}
  if step and (step not in exact or body!=exact[step]):raise PermissionError('Exact five bag changes only')
  return super().call(path,method,body,params,step)
 def read(self,label,host,path,method='GET',params=None,body=None):
  for attempt in range(3):
   self.guard();key='wb-pause:'+hashlib.sha256((self.wb.token+host+path).encode()).hexdigest()
   until=float((self.db.get(key)or{}).get('until',0))
   if until>self.deadline:raise RuntimeError('Cooldown outside bounded execution')
   while until>time.time():
    self.s.update(status='waiting_provider',wait_endpoint=path,resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());self.save();time.sleep(min(25,max(.1,until-time.time())));self.guard()
   try:
    value=self.wb.read(host,path,method,params=params,body=body)
    self.s[label]=dict(data=value,observed_at=stamp());self.save();return value
   except RuntimeError as e:
    if str(e).startswith('Shared provider cooldown')or str(e).startswith('WB read HTTP 429'):continue
    raise
  raise RuntimeError('Bounded read429retry exhausted')
 def execute(self):
  self.guard();self.wb.identity()
  previous=self.db.get(PREV+':execution')
  if not previous or previous.get('status')!='verified_all7' or not previous.get('after'):raise PermissionError('Earlier independent changes must be WB verified first; never repeat them')
  before=previous['after'];ids=sorted(map(int,before))
  age=time.time()-datetime.datetime.fromisoformat(previous['readback_at']).timestamp()
  if not 0<=age<=300:
   before=self.configs(ids);baseline_time=time.time()
  else:
   self.s['baseline_reused_from']=PREV+':execution';baseline_time=time.time()-age
  validate(before)
  inv=self.read('catalog',HOST,'/adv/v1/promotion/count')
  active={r['advertId']for g in inv.get('adverts',[])if g['status']==9 for r in g.get('advert_list',[])}
  if active!={int(k)for k,c in before.items()if c['status']==9}:raise ValueError('Active catalogue changed')
  minimum=self.read('clutch_minimum',HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':41519741,'nm_ids':[299369077],'payment_type':'cpc','placement_types':['search']})
  v=[b['value']for row in minimum.get('bids',[])if row['nm_id']==299369077 for b in row['bids']if b['type']=='search'and b['currency']=='RUB']
  if len(v)!=1 or not 0<v[0]<=163:raise ValueError('Current clutch minimum exceeds approved rate')
  quotes=self.db.get('ip_agent:growth_proposal:2026-12-03:v1:quotes_only_v3')or{}
  m=quotes.get('minimum_bags',{});values=[b['value']for r in m.get('data',{}).get('bids',[])if r['nm_id']==820379071 for b in r['bids']if b['type']=='recommendation'and b['currency']=='RUB']
  if values!=[295] or time.time()-datetime.datetime.fromisoformat(m['observed_at']).timestamp()>7200:raise ValueError('Dated bag quote missing/stale/changed')
  wanted=ADD+[299369077]
  stock=self.read('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-03','end':'2026-12-03'},'pastPeriod':{'start':'2026-12-02','end':'2026-12-02'},'nmIds':wanted,'skipDeletedNm':False,'limit':1000,'offset':0})
  products={x['product']['nmId']:x['product']for x in stock['data']['products']}
  if set(products)!=set(wanted)or any(products[n]['stocks']['wb']<=0 for n in wanted):raise ValueError('Current positive FBO required')
  names={x['nm']:x['sku']for x in ITEMS}|{299369077:'119-NoelBag-darkblack'}
  if any(products[n]['vendorCode'].casefold()!=names[n].casefold()for n in wanted)or any(products[n]['subjectId']!=50 for n in ADD):raise ValueError('Stock identity/subject mismatch')
  prices=self.read('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':ADD})
  ps={x['nmID']:x for x in prices['data']['listGoods']}
  if set(ps)!=set(ADD):raise ValueError('Price coverage')
  economics={}
  for a in ITEMS:
   pr=ps[a['nm']]
   if pr['currencyIsoCode4217']!='RUB'or pr['vendorCode'].casefold()!=a['sku'].casefold():raise ValueError('Price identity/currency')
   price=min(x.get('clubDiscountedPrice',x['discountedPrice'])for x in pr['sizes'])
   after=price*.335-a['cost']-2*a['logistics']-a['storage3']
   if price<=0 or after<=0:raise ValueError('Conditional stress scenario no longer supports5%')
   economics[str(a['nm'])]=dict(price=price,conditional_after_ads=round(after,2),not_expected_profit=True)
  if time.time()-baseline_time>900 or time.time()-datetime.datetime.fromisoformat(m['observed_at']).timestamp()>7200:raise ValueError('Preflight aged during provider wait; no writes')
  self.s.update(before=before,before_at=stamp(),economics=economics,planned={});self.save();expected=copy.deepcopy(before)
  membership={'nms':[{'advert_id':42215760,'nms':{'add':ADD,'delete':[]}}]}
  self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=membership,params=None);self.save()
  response=self.call('/adv/v0/auction/nms','PATCH',membership,step='membership')
  if len(response.get('nms',[]))!=1 or response['nms'][0]['advert_id']!=42215760 or set(response['nms'][0]['nms']['added'])!=set(ADD)or response['nms'][0]['nms']['deleted']:raise ValueError('Membership response mismatch; never replay')
  subject=copy.deepcopy(before['42215760']['nms'][0]['subject'])
  for n in ADD:expected['42215760']['nms'].append(dict(nmId=n,subject=subject,bids=[dict(type='recommendations',value=295)]))
  self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=bid_body(),params=None);self.save()
  self.call('/api/advert/v1/bids','PATCH',bid_body(),step='bids')
  next(x for x in expected['41519741']['nms']if x['nmId']==299369077)['bids']=[dict(type='search',value=163)]
  self.s['status']='awaiting_readback';self.save();time.sleep(35)
  after=self.configs(ids);differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all5'if not differences else'attention');self.save()
  if differences:raise ValueError('Final WB readback has unexpected differences')
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  actions=[dict(kind='add',campaign=42215760,nm=a['nm'],sku=a['sku'],placement='recommendations',target_bid_minor=295)for a in ITEMS]+[dict(kind='raise_bid',campaign=41519741,nm=299369077,sku='119-NoelBag-darkblack',placement='search',stored_bid_minor=155,target_bid_minor=163)]
  self.db.put(ROOT+':reporting-approval',dict(actions=actions,reporting_only=True,wb_authority=False))
  self.db.put(ROOT+':verified_summary',dict(status='verified_all5',readback_at=self.s['readback_at'],actions=actions,other_differences=[],budgets_changed=False,umbrella_changed=False,belt_changed=False))
  registry=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in registry.get('records',[])):
   registry.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',registry)
  for a in actions:
   digest=hashlib.sha256(json.dumps({k:a.get(k)for k in('campaign','nm','kind','placement','stored_bid_minor','target_bid_minor')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
   self.db.put('advertising:ip:action-once:v1:'+digest,dict(status='verified',execution_key=ROOT+':execution',readback_at=self.s['readback_at']))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution, no replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','readback_at')}))
if __name__=='__main__':Apply().run()

