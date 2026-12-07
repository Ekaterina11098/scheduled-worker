"""Owner-approved three bag growth actions. No funding/status/price/Telegram writes."""
import sys,json,time,datetime,copy,hashlib,requests
sys.path.insert(0,'scripts')
from ip_apply_review6_20261206 import Apply as Six,ALL19,project
from owner_ad_tests23 import stamp
ROOT='ip_agent:bag_growth3:2026-12-07:v1';HOST='advert-api.wildberries.ru'
APPROVAL=dict(png_sha256='b9093aa67d9d9b68a03c957b89a7dc870badd8b8f13ceaefa1367977b77e7d18',status='approved',cabinet='token_2',owner_instruction='Делай: три предложения по усилению сумок из PNG 7 декабря',expires_at='2026-12-07T20:59:59+00:00',budgets=False,status_changes=False,telegram=False,actions=[
 dict(kind='raise_bid',campaign=42197035,nm=499655251,sku='527-NoelBag-coffee',placement='recommendations',stored_bid_minor=295,target_bid_minor=309),
 dict(kind='raise_bid',campaign=42215512,nm=264708688,sku='044-NoelBag-black',placement='recommendations',stored_bid_minor=295,target_bid_minor=309),
 dict(kind='add',campaign=42215512,nm=808733174,sku='620-AngelaBag-beige',placement='recommendations',target_bid_minor=295)])
NAMES={a['nm']:a['sku']for a in APPROVAL['actions']}
def plans(before):
 expected=copy.deepcopy(before);groups={};already=[];membership=[]
 for a in APPROVAL['actions'][:2]:
  c=before[str(a['campaign'])];n=next((x for x in c['nms']if x['nmId']==a['nm']),None)
  if n is None or n['bids']not in([{'type':'recommendations','value':295}],[{'type':'recommendations','value':309}]):raise ValueError('Approved old/target bid state changed')
  if n['bids'][0]['value']==309:already.append(a)
  else:groups.setdefault(a['campaign'],[]).append(dict(nm_id=a['nm'],placement='recommendations',bid_kopecks=309))
  next(x for x in expected[str(a['campaign'])]['nms']if x['nmId']==a['nm'])['bids']=[dict(type='recommendations',value=309)]
 dest=before['42215512'];n=next((x for x in dest['nms']if x['nmId']==808733174),None)
 if n is not None:
  if n['bids']!=[dict(type='recommendations',value=295)]:raise ValueError('Existing620 bid changed')
  already.append(APPROVAL['actions'][2])
 else:
  if len(dest['nms'])>=50:raise ValueError('Destination full')
  membership=[dict(advert_id=42215512,nms=dict(add=[808733174],delete=[]))]
  subject=copy.deepcopy(next(x for x in dest['nms']if x['nmId']==264708688)['subject'])
  expected['42215512']['nms'].append(dict(nmId=808733174,subject=subject,bids=[dict(type='recommendations',value=295)]))
  groups.setdefault(42215512,[]).append(dict(nm_id=808733174,placement='recommendations',bid_kopecks=295))
 return {'nms':membership},{'bids':[dict(advert_id=c,nm_bids=v)for c,v in sorted(groups.items())]},expected,already
def validate(before,active,stock):
 if {int(k)for k,c in before.items()if c['status']==9}!=set(active):raise ValueError('Active catalogue/baseline mismatch')
 for cid in (42197035,42215512):
  c=before[str(cid)]
  if c['status']!=9 or c['currency']!='RUB'or c['settings']['paymentType']!='cpc'or c['settings']['placements']!=['recommendations']:raise ValueError('Approved placement/status/currency changed')
 for n,name in NAMES.items():
  if stock[n]['stocks']['wb']<=0:raise ValueError('Action FBO exhausted')
  if stock[n]['vendorCode'].casefold()!=name.casefold():raise ValueError('SKU identity changed')
 for cid,c in before.items():
  if int(cid)!=42215512 and c['status']==9 and any(x['nmId']==808733174 for x in c['nms']):raise ValueError('620 already active elsewhere')
class Apply(Six):
 def __init__(self):
  super().__init__();self.wb.READS=set(self.wb.READS)|{('POST',HOST,'/api/advert/v1/bids/min')}
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact growth3 approval changed/expired')
 def read(self,label,host,path,method='GET',params=None,body=None):
  allowed={('GET',HOST,'/adv/v1/promotion/count'),('POST',HOST,'/api/advert/v1/bids/min'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter'),('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products')}
  if(method,host,path)not in allowed:raise PermissionError('Read boundary')
  for attempt in range(3):
   self.guard();key='wb-pause:'+hashlib.sha256((self.wb.token+host+path).encode()).hexdigest();until=float((self.db.get(key)or{}).get('until',0))
   if host=='discounts-prices-api.wildberries.ru':until=max(until,float((self.db.get('wb-price-category:token_2:until')or{}).get('until',0)))
   if until>self.deadline:raise RuntimeError('Cooldown outside execution')
   while until>time.time():
    self.s.update(status='waiting_provider',wait_endpoint=path,resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());self.save();time.sleep(min(25,max(.1,until-time.time())));self.guard()
   try:
    value=self.wb.read(host,path,method,params=params,body=body)
    if host=='discounts-prices-api.wildberries.ru':self.db.put('wb-price-category:token_2:until',dict(until=time.time()+905,basis='shared price interval'))
    self.s[label]=dict(data=value,observed_at=stamp());self.save();return value
   except requests.RequestException:
    if attempt==2:raise RuntimeError('Read-only network retries exhausted')
    time.sleep(3)
   except RuntimeError as e:
    if str(e).startswith('Shared provider cooldown')or str(e).startswith('WB read HTTP 429'):continue
    raise
  raise RuntimeError('Read retries exhausted')
 def execute(self):
  self.guard();self.wb.identity()
  inv=self.read('inventory',HOST,'/adv/v1/promotion/count');catalog=[(g['status'],x['advertId'])for g in inv['adverts']for x in g['advert_list']]
  if len(catalog)!=inv['all']or len({n for s,n in catalog})!=inv['all']:raise ValueError('Catalogue coverage')
  active=sorted(n for s,n in catalog if s==9)
  ids=sorted(set(ALL19)|set(active));before=self.configs(ids);baseline_at=stamp()
  # Same category50, paymentCPC, recommendations. One quote reused across exact matched subjects.
  q=self.read('minimum_bags',HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':42197035,'nm_ids':[499655251],'payment_type':'cpc','placement_types':['recommendation']})
  vals=[b['value']for r in q.get('bids',[])if r['nm_id']==499655251 for b in r['bids']if b['type']=='recommendation'and b['currency']=='RUB']
  if len(vals)!=1 or not 0<vals[0]<=295:raise ValueError('Category minimum exceeds approved new bid')
  subjects=[next(x for x in before[str(c)]['nms']if x['nmId']==n)['subject']['id']for c,n in [(42197035,499655251),(42215512,264708688)]]
  if subjects!=[50,50]:raise ValueError('Category quote cannot be reused')
  pr=self.read('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':sorted(NAMES)})
  ps={p['nmID']:p for p in pr['data']['listGoods']}
  if set(ps)!=set(NAMES):raise ValueError('Price coverage')
  st=self.read('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-07','end':'2026-12-07'},'pastPeriod':{'start':'2026-12-06','end':'2026-12-06'},'nmIds':sorted(NAMES),'skipDeletedNm':False,'limit':1000,'offset':0})
  stock={p['product']['nmId']:p['product']for p in st['data']['products']}
  if set(stock)!=set(NAMES):raise ValueError('Stock scope')
  economics={}
  for n,cost,log,storage in [(499655251,860.606164874552,150,32.46),(264708688,852.7321520951888,136,14.79),(808733174,1250,197,14.64)]:
   p=ps[n]
   if p['currencyIsoCode4217']!='RUB'or p['vendorCode'].casefold()!=NAMES[n].casefold():raise ValueError('Price identity/currency')
   price=min(z.get('clubDiscountedPrice',z['discountedPrice'])for z in p['sizes']);res=price*.335-cost-2*log-storage
   if res<=0:raise ValueError('Conditional5% scenario no longer supports growth')
   economics[str(n)]=dict(price=price,conditional_after_ads=round(res,2),not_expected_profit=True)
  validate(before,active,stock)
  if any(p['subjectId']!=50 for p in stock.values()):raise ValueError('Stock category differs')
  membership,bids,expected,already=plans(before)
  if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or any(time.time()-datetime.datetime.fromisoformat(self.s[k]['observed_at']).timestamp()>1800 for k in ('stock','prices')):raise ValueError('Preflight aged; no writes')
  self.s.update(before=before,before_at=baseline_at,stock_validated=stock,economics=economics,active_ids=active,already_at_target=already,expected=expected,planned={});self.save()
  if membership['nms']:
   self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=membership,params=None);self.save()
   v=self.call('/adv/v0/auction/nms','PATCH',membership,step='membership')
   if v.get('nms')!=[dict(advert_id=42215512,nms=dict(added=[808733174],deleted=[]))]:raise ValueError('Membership receipt mismatch; never replay')
  if bids['bids']:
   self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=bids,params=None);self.save();self.call('/api/advert/v1/bids','PATCH',bids,step='bids')
  self.s['status']='awaiting_readback';self.save()
  after=self.configs(ids);differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all3'if not differences else'attention');self.save()
  if differences:raise ValueError('WB readback differs; no automatic recovery')
  self.db.put(ROOT+':verified_summary',dict(status='verified_all3',actions=APPROVAL['actions'],readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],budgets_changed=False,status_changes_requested=False,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  self.db.put(ROOT+':reporting-approval',dict(actions=APPROVAL['actions'],reporting_only=True,wb_authority=False))
  registry=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in registry.get('records',[])):
   registry.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',registry)
  for a in APPROVAL['actions']:
   digest=hashlib.sha256(json.dumps({k:a.get(k)for k in('campaign','nm','kind','placement','stored_bid_minor','target_bid_minor')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
   self.db.put('advertising:ip:action-once:v1:'+digest,dict(status='verified',execution_key=ROOT+':execution',readback_at=self.s['readback_at']))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution retained; do not replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','readback_at')}))
if __name__=='__main__':Apply().run()