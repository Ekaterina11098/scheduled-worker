"""Read confirmed membership before applying only missing approved bids. Never repeat addition."""
import sys,json,time,copy,datetime
sys.path.insert(0,'scripts')
import ip_bag_growth3_20261207 as approved
from ip_apply_review6_20261206 import project,ALL19
from owner_ad_tests23 import stamp
ROOT=approved.ROOT+':bids_after_cache';HOST=approved.HOST
def remaining(current,expected,original):
 groups={};target=copy.deepcopy(current)
 for a in approved.APPROVAL['actions']:
  cid=str(a['campaign']);n=next((x for x in current[cid]['nms']if x['nmId']==a['nm']),None)
  if n is None:raise ValueError('Accepted member not confirmed; no membership replay')
  if a['kind']=='raise_bid'and n['bids']not in([dict(type='recommendations',value=295)],[dict(type='recommendations',value=309)]):raise ValueError('Bid drift outside approval')
  desired=[dict(type='recommendations',value=a['target_bid_minor'])]
  if a['kind']=='add'and (len(n['bids'])!=1 or n['bids'][0]['type']!='recommendations'):raise ValueError('Unexpected new member placement')
  if n['bids']!=desired:groups.setdefault(a['campaign'],[]).append(dict(nm_id=a['nm'],placement='recommendations',bid_kopecks=a['target_bid_minor']))
  next(x for x in target[cid]['nms']if x['nmId']==a['nm'])['bids']=desired
 if set(current)!=set(expected)or any(project(target[k])!=project(expected[k])for k in expected):raise ValueError('Unapproved drift in current configuration')
 return {'bids':[dict(advert_id=c,nm_bids=v)for c,v in sorted(groups.items())]},target
class Recover(approved.Apply):
 def save(self):self.db.put(ROOT+':execution',self.s)
 def call(self,path,method='GET',body=None,params=None,step=None):
  if step and (step!='bids'or method!='PATCH'or path!='/api/advert/v1/bids'):raise PermissionError('Recovery cannot repeat membership or other writes')
  return super().call(path,method,body,params,step)
 def execute(self):
  self.guard();self.wb.identity();src=self.db.get(approved.ROOT+':execution')or{}
  if src.get('status')!='attention'or src.get('wb_write_attempts')!=2 or src.get('steps',{}).get('membership',{}).get('status')!='accepted'or src.get('steps',{}).get('bids',{}).get('status')!='rejected'or src['steps']['bids'].get('http')!=400:raise ValueError('Recovery source not definitive membership-accepted/bids-rejected')
  if src['steps']['bids']['response'].get('detail')!='nomenclature 808733174 not found in advert':raise ValueError('Unexpected rejection')
  expected=src['expected'];ids=sorted(map(int,expected));self.s.update(original_execution_key=approved.ROOT+':execution',membership_replays=0);self.save()
  current=self.configs(ids);baseline_at=stamp()
  bids,target=remaining(current,expected,src['before'])
  self.s.update(before=current,before_at=baseline_at,expected=target,planned={});self.save()
  if bids['bids']:
   st=self.read('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-07','end':'2026-12-07'},'pastPeriod':{'start':'2026-12-06','end':'2026-12-06'},'nmIds':sorted(approved.NAMES),'skipDeletedNm':False,'limit':1000,'offset':0})
   stock={p['product']['nmId']:p['product']for p in st['data']['products']}
   if set(stock)!=set(approved.NAMES):raise ValueError('Fresh stock coverage')
   approved.validate(current,[int(k)for k,c in current.items()if c['status']==9],stock)
   pr=self.read('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':sorted(approved.NAMES)})
   ps={p['nmID']:p for p in pr['data']['listGoods']}
   if set(ps)!=set(approved.NAMES):raise ValueError('Price coverage')
   for n,cost,log,storage in [(499655251,860.606164874552,150,32.46),(264708688,852.7321520951888,136,14.79),(808733174,1250,197,14.64)]:
    p=ps[n]
    if p['currencyIsoCode4217']!='RUB'or p['vendorCode'].casefold()!=approved.NAMES[n].casefold():raise ValueError('Price identity/currency')
    price=min(z.get('clubDiscountedPrice',z['discountedPrice'])for z in p['sizes'])
    if price*.335-cost-2*log-storage<=0:raise ValueError('Conditional5% scenario no longer supports growth')
   quote=src['minimum_bags'];vals=[b['value']for r in quote['data']['bids']for b in r['bids']if b['type']=='recommendation'and b['currency']=='RUB']
   if len(vals)!=1 or not 0<vals[0]<=295 or time.time()-datetime.datetime.fromisoformat(quote['observed_at']).timestamp()>7200:raise ValueError('Minimum expired/changed')
   if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or any(time.time()-datetime.datetime.fromisoformat(self.s[k]['observed_at']).timestamp()>1800 for k in ('stock','prices')):raise ValueError('Preflight aged')
   self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=bids,params=None);self.save();self.call('/api/advert/v1/bids','PATCH',bids,step='bids')
   self.s['status']='awaiting_readback';self.save();after=self.configs(ids)
  else:after=current;self.s['all_already_at_target']=True
  differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all3'if not differences else'attention');self.save()
  if differences:raise ValueError('Readback differs; no automatic recovery')
  src.update(status='verified_all3',after=after,readback_at=self.s['readback_at'],unexpected_differences=[],recovery_execution_key=ROOT+':execution',original_rejection_retained=True);self.db.put(approved.ROOT+':execution',src)
  summary=dict(status='verified_all3',actions=approved.APPROVAL['actions'],readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],budgets_changed=False,status_changes_requested=False,telegram=0,recovery_execution_key=ROOT+':execution')
  self.db.put(approved.ROOT+':verified_summary',summary);self.db.put(approved.ROOT+':approval',dict(approved.APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  self.db.put(approved.ROOT+':reporting-approval',dict(actions=approved.APPROVAL['actions'],reporting_only=True,wb_authority=False))
  reg=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==approved.ROOT+':execution'for r in reg.get('records',[])):
   reg.setdefault('records',[]).append(dict(approval_key=approved.ROOT+':reporting-approval',execution_key=approved.ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',reg)
  import hashlib
  for a in approved.APPROVAL['actions']:
   digest=hashlib.sha256(json.dumps({k:a.get(k)for k in('campaign','nm','kind','placement','stored_bid_minor','target_bid_minor')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
   self.db.put('advertising:ip:action-once:v1:'+digest,dict(status='verified',execution_key=approved.ROOT+':execution',readback_at=self.s['readback_at']))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing recovery retained; no replay')
  self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','readback_at')}))
if __name__=='__main__':Recover().run()