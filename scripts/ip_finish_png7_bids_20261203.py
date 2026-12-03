"""Bids-only recovery of approved Dec2 actions; membership/archive never replayed."""
import copy,time,json,datetime
from ip_apply_png7_20261202 import Runner,ROOT,APPROVAL,RAISE,ADD,project
from owner_ad_tests23 import State,ReadWB,stamp
FIX=ROOT+':bids_fix:2026-12-03'

def reconcile(original,current):
 expected=copy.deepcopy(original)
 expected['36514081']['nms']=[n for n in expected['36514081']['nms'] if n['nmId']!=453951161]
 expected['41519685']['status']=7
 subject=copy.deepcopy(expected['42215512']['nms'][0]['subject'])
 for n in ADD:expected['42215512']['nms'].append(dict(nmId=n,subject=subject,bids=[dict(type='recommendations',value=295)]))
 pending=[]
 for c,n,p in RAISE:
  actual=next((x for x in current[str(c)]['nms'] if x['nmId']==n),None)
  if not actual or actual['bids'] not in ([dict(type=p,value=295)],[dict(type=p,value=309)]):raise ValueError('Unapproved current bid or missing SKU')
  next(x for x in expected[str(c)]['nms'] if x['nmId']==n)['bids']=copy.deepcopy(actual['bids'])
  if actual['bids']==[dict(type=p,value=295)]:pending.append((c,n,p))
 diff=[k for k in expected if project(expected[k])!=project(current[k])]
 if diff:raise ValueError('Changes outside approved result: '+','.join(diff))
 return pending

def bid_body(pending):
 groups={}
 for c,n,p in pending:
  if (c,n,p) not in RAISE or p not in ('search','recommendations'):raise PermissionError('Exact three raises only')
  groups.setdefault(c,[]).append(dict(nm_id=n,bid_kopecks=309,placement=p))
 return dict(bids=[dict(advert_id=c,nm_bids=v)for c,v in sorted(groups.items())])

class Finish(Runner):
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+3*3600
  self.s=dict(status='preflight',steps={},wb_write_attempts=0,telegram_sends=0,started_at=stamp())
 def save(self):
  self.db.put(FIX+':execution',self.s)
  if hasattr(self,'original'):
   self.original.update(status=self.s['status'],recovery_key=FIX+':execution',recovery_error=self.s.get('error'))
   self.db.put(ROOT+':execution',self.original)
 def call(self,path,method='GET',body=None,params=None,step=None):
  if (method,path)not in (('GET','/api/advert/v3/adverts'),('PATCH','/api/advert/v1/bids')):raise PermissionError('Bids-only recovery boundary')
  if step and (step!='bids' or body!=bid_body(self.s['pending'])):raise PermissionError('Exact pending bid scope')
  return super().call(path,method,body,params,step)
 def execute(self):
  self.guard();self.wb.identity()
  self.original=self.db.get(ROOT+':execution')
  if self.original.get('status')!='attention' or self.original['steps']['membership']['status']!='accepted' or self.original['steps']['archive']['status']!='accepted' or self.original['steps']['bids']['status']!='rejected' or self.original['steps']['bids']['http']!=400:raise PermissionError('Unexpected original execution; inspect, never replay')
  ids=list(map(int,self.original['before']))
  before=self.configs(ids);pending=reconcile(self.original['before'],before)
  self.s.update(before=before,before_at=stamp(),pending=pending,planned={});self.save()
  if pending:
   wanted=[n for c,n,p in pending]
   stock=self.wb.read('seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-03','end':'2026-12-03'},'pastPeriod':{'start':'2026-12-02','end':'2026-12-02'},'nmIds':wanted,'skipDeletedNm':False,'limit':1000,'offset':0})
   products={x['product']['nmId']:x['product']for x in stock['data']['products']}
   if set(products)!=set(wanted) or any(products[n]['stocks']['wb']<=0 for n in wanted):raise ValueError('Positive current FBO required for raises')
   self.s.update(stock=products,stock_at=stamp());self.save()
   body=bid_body(pending)
   self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=body,params=None);self.save()
   self.call('/api/advert/v1/bids','PATCH',body,step='bids')
   self.s['status']='awaiting_readback';self.save()
   time.sleep(35)
   after=self.configs(ids)
  else:after=before
  expected=copy.deepcopy(before)
  for c,n,p in RAISE:next(x for x in expected[str(c)]['nms']if x['nmId']==n)['bids']=[dict(type=p,value=309)]
  differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all7' if not differences else 'attention',budget_requests=0)
  self.save()
  if differences:raise ValueError('Unexpected final WB readback')
  self.original.update(after=after,readback_at=self.s['readback_at'],status='verified_all7',unexpected_differences=[],bids_recovery=self.s['steps'],original_rejected_bids=copy.deepcopy(self.original['steps']['bids']))
  self.db.put(ROOT+':execution',self.original)
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  self.db.put(ROOT+':verified_summary',dict(status='verified_all7',readback_at=self.s['readback_at'],changes=APPROVAL,other_differences=[],recovery_key=FIX+':execution'))
 def run(self):
  if self.db.get(FIX+':execution'):raise RuntimeError('Recovery already claimed, never replay')
  self.guard()
  if not self.db.put(FIX+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','readback_at')}))
if __name__=='__main__':Finish().run()

