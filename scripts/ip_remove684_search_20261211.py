"""Exactly one owner-approved removal from42139004. No bids/budget/status/price/Telegram writes."""
import sys,json,time,datetime,copy,hashlib
sys.path.insert(0,'scripts')
from ip_apply_review6_20261206 import Apply as Six,ALL19,project
from owner_ad_tests23 import stamp
ROOT='ip_agent:remove684_search:2026-12-11:v1';HOST='advert-api.wildberries.ru';CID=42139004
NAMES={1123677453:'684-CelineaBag-grey'}
APPROVAL=dict(status='approved',cabinet='token_2',owner_instruction='Исключить684-CelineaBag-greyТОЛЬКОиз42139004;остальныетоварыставкибюджетынеменять;проверитьWBreadback',expires_at='2026-12-11T20:59:59+00:00',actions=[dict(kind='remove',campaign=CID,nm=n,sku=s)for n,s in sorted(NAMES.items())],budgets=False,status_changes=False,bid_changes=False,prices=False,telegram=False)
def plans(before):
 c=before[str(CID)]
 if c['status']not in(9,11)or c['currency']!='RUB'or c['settings']['paymentType']!='cpc'or c['settings']['placements']!=['search']:raise ValueError('Target campaign configuration changed')
 have={n['nmId']for n in c['nms']}
 if have not in ({301009145,1123677453,432477169,437649120,437650056},{301009145,432477169,437649120,437650056}):raise ValueError('Five-SKU approved baseline drift; do not broaden removal')
 deletes=sorted(set(NAMES)&have);expected=copy.deepcopy(before)
 expected[str(CID)]['nms']=[n for n in c['nms']if n['nmId']not in NAMES]
 body={'nms':[dict(advert_id=CID,nms=dict(add=[],delete=deletes))]}if deletes else{'nms':[]}
 return body,expected,sorted(set(NAMES)-have)
class Apply(Six):
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact one-removal approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  if step:
   if step!='membership'or method!='PATCH'or path!='/adv/v0/auction/nms'or params is not None:raise PermissionError('Removal-only endpoint boundary')
   groups=body.get('nms',[])if isinstance(body,dict)else[]
   if len(groups)!=1 or groups[0].get('advert_id')!=CID or groups[0].get('nms',{}).get('add')!=[]or not set(groups[0]['nms'].get('delete',[]))or not set(groups[0]['nms']['delete'])<=set(NAMES):raise PermissionError('Only exact approved removal subset')
  elif method!='GET'or path!='/api/advert/v3/adverts':raise PermissionError('Read boundary')
  return super().call(path,method,body,params,step)
 def execute(self):
  self.guard();self.wb.identity()
  inv=self.read('inventory',HOST,'/adv/v1/promotion/count');catalog={x['advertId']:g['status']for g in inv['adverts']for x in g['advert_list']}
  if len(catalog)!=inv['all']or sum(len(g['advert_list'])for g in inv['adverts'])!=inv['all']:raise ValueError('Catalogue coverage')
  ids=sorted(set(ALL19)|{n for n,s in catalog.items()if s==9});before=self.configs(ids);baseline_at=stamp();body,expected,already=plans(before)
  self.s.update(before=before,before_at=baseline_at,expected=expected,already_absent=already,planned={},active_ids=sorted(n for n,s in catalog.items()if s==9));self.save()
  if body['nms']:
   st=self.read('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-11','end':'2026-12-11'},'pastPeriod':{'start':'2026-12-10','end':'2026-12-10'},'nmIds':sorted(NAMES),'skipDeletedNm':False,'limit':1000,'offset':0})
   products={x['product']['nmId']:x['product']for x in st['data']['products']}
   if set(products)!=set(NAMES)or any(products[n]['vendorCode'].casefold()!=NAMES[n].casefold()for n in NAMES):raise ValueError('Exact SKU identity/coverage changed')
   if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or time.time()-datetime.datetime.fromisoformat(self.s['stock']['observed_at']).timestamp()>1800:raise ValueError('Preflight aged')
   self.s['stock_validated']=products;self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=body,params=None);self.save()
   r=self.call('/adv/v0/auction/nms','PATCH',body,step='membership');rr=r.get('nms',[])
   if len(rr)!=1 or rr[0]['advert_id']!=CID or rr[0]['nms']['added']!=[]or set(rr[0]['nms']['deleted'])!=set(body['nms'][0]['nms']['delete']):raise ValueError('Removal receipt mismatch; never replay')
   self.s['status']='awaiting_readback';self.save();after=self.configs(ids)
  else:after=before;self.s['all_already_absent']=True
  differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_removed684'if not differences else'attention',bid_requests=0,status_requests=0,other_campaign_writes=0);self.save()
  if differences:raise ValueError('Final readback differs; no automatic recovery')
  self.db.put(ROOT+':verified_summary',dict(status='verified_removed684',actions=APPROVAL['actions'],readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],budgets_changed=False,bid_changes=False,status_changes=False,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']))
  self.db.put(ROOT+':reporting-approval',dict(actions=APPROVAL['actions'],reporting_only=True,wb_authority=False))
  reg=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in reg.get('records',[])):
   reg.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',reg)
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