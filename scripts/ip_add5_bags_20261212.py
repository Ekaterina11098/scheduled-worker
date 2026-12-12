"""Exactly five owner-approved additions, recommendations295kopecks. No budget/status/price/TG writes."""
import sys,json,time,datetime,copy,hashlib
sys.path.insert(0,'scripts')
from ip_apply11_png_20261211 import Apply as Prior
from ip_apply_review6_20261206 import ALL19,project
from owner_ad_tests23 import stamp
ROOT='ip_agent:add5_bags:2026-12-12:v1';HOST='advert-api.wildberries.ru'
SOURCE='ip_agent:remove018_fund2:2026-12-12:v1:execution'
EVIDENCE='ip_agent:bag_candidates:2026-12-12:v1:read'
ACTIONS=[{'kind': 'add', 'campaign': 42215512, 'nm': 491575748, 'sku': '524-SamiraBag-black', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197457, 'nm': 526164573, 'sku': '545-GazelBag-darkbrown', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197457, 'nm': 809062616, 'sku': '663-CelineaBag-beige', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197457, 'nm': 809061071, 'sku': '659-FioreBag-green', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197035, 'nm': 260171371, 'sku': '041-NoelBag-beige', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}]
BASIS={'491575748': {'sku': '524-SamiraBag-black', 'cost': 1496.5482022471908, 'log': 204.0, 'storage': 23.52}, '526164573': {'sku': '545-GazelBag-darkbrown', 'cost': 2127.316263736264, 'log': 246.0, 'storage': 14.22}, '809062616': {'sku': '663-CelineaBag-beige', 'cost': 1357.9734545454546, 'log': 337.0, 'storage': 58.980000000000004}, '809061071': {'sku': '659-FioreBag-green', 'cost': 1461.9332075471698, 'log': 188.0, 'storage': 23.28}, '260171371': {'sku': '041-NoelBag-beige', 'cost': 851.1624168514412, 'log': 140.0, 'storage': 15.51}}
APPROVAL={'status': 'approved', 'cabinet': 'token_2', 'png_sha256': '8dd220688c76e4669b547cdbe222963e9c7158fe83c8cde69eafd35b563e9c55', 'actions': [{'kind': 'add', 'campaign': 42215512, 'nm': 491575748, 'sku': '524-SamiraBag-black', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197457, 'nm': 526164573, 'sku': '545-GazelBag-darkbrown', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197457, 'nm': 809062616, 'sku': '663-CelineaBag-beige', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197457, 'nm': 809061071, 'sku': '659-FioreBag-green', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}, {'kind': 'add', 'campaign': 42197035, 'nm': 260171371, 'sku': '041-NoelBag-beige', 'placement': 'recommendations', 'target_bid_minor': 295, 'research_test': True}], 'owner_instruction': 'Делай все 5 добавлений из PNG по 2,95 ₽ в рекомендации. Бюджеты и остальные настройки не меняй. После проверь результат чтением WB, в ТГ ничего не отправляй.', 'expires_at': '2026-12-12T20:59:59+00:00', 'funding': False, 'status_changes': False, 'prices': False, 'telegram': False, 'other_changes': False}
NAMES={a['nm']:a['sku']for a in ACTIONS};GROW=ACTIONS;ADDS={a['nm']:a['campaign']for a in ACTIONS}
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
 def save(self):self.db.put(ROOT+':execution',self.s)
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact five-additions approval changed/expired')
 def call(self,path,method='GET',body=None,params=None,step=None):
  if (method,path)not in({('PATCH','/adv/v0/auction/nms'),('PATCH','/api/advert/v1/bids')}if step else{('GET','/api/advert/v3/adverts')}):raise PermissionError('No budget/status/start/price/TG endpoints')
  if step=='membership':
   if params is not None or any(g['advert_id']not in set(ADDS.values())or g['nms']['delete']or any(ADDS.get(n)!=g['advert_id']for n in g['nms']['add'])for g in body['nms']):raise PermissionError('Only exact five additions')
  elif step=='bids':
   if params is not None or any(any(ADDS.get(n['nm_id'])!=g['advert_id']or n['placement']!='recommendations'or n['bid_kopecks']!=295 for n in g['nm_bids'])for g in body['bids']):raise PermissionError('Only exact new SKU295 bids')
  elif step:raise PermissionError('Unknown mutation step')
  return super().call(path,method,body,params,step)
 def fresh(self,label,only_growth=True):
  st=self.read(label+'_stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-12','end':'2026-12-12'},'pastPeriod':{'start':'2026-12-11','end':'2026-12-11'},'nmIds':sorted(NAMES),'skipDeletedNm':False,'limit':1000,'offset':0})
  stock={p['product']['nmId']:p['product']for p in st['data']['products']}
  if set(stock)!=set(NAMES)or any(stock[n]['vendorCode'].casefold()!=NAMES[n].casefold()or stock[n]['subjectId']!=50 or stock[n]['stocks']['wb']<=0 for n in NAMES):raise ValueError('Fresh FBO/category/identity changed')
  src=self.db.get(EVIDENCE)or{};quote=src.get('prices',{})
  if src.get('status')=='complete'and time.time()-datetime.datetime.fromisoformat(quote['observed_at']).timestamp()<1800:
   pr=quote['data'];self.s[label+'_prices']=quote;self.s[label+'_price_basis']=EVIDENCE;self.save()
  else:pr=self.read(label+'_prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':sorted(NAMES)})
  ps={p['nmID']:p for p in pr['data']['listGoods']};econ={}
  if not set(NAMES)<=set(ps):raise ValueError('Price coverage')
  for n in NAMES:
   p=ps[n];e=BASIS[str(n)]
   if p['currencyIsoCode4217']!='RUB'or p['vendorCode'].casefold()!=NAMES[n].casefold():raise ValueError('Price identity/currency')
   price=min(z.get('clubDiscountedPrice')if z.get('clubDiscountedPrice')is not None else z['discountedPrice']for z in p['sizes']);res=price*.335-e['cost']-2*e['log']-e['storage']
   if res<=0:raise ValueError('Conditional5% scenario no longer supports addition')
   econ[str(n)]=dict(price=price,fbo=stock[n]['stocks']['wb'],conditional_after5=round(res,2),not_expected_profit=True)
  self.s[label+'_validated']=dict(stock=stock,economics=econ);self.save()
 def execute(self):
  self.guard();self.wb.identity();inv=self.read('inventory',HOST,'/adv/v1/promotion/count');cat={x['advertId']:g['status']for g in inv['adverts']for x in g['advert_list']}
  if len(cat)!=inv['all']or sum(len(g['advert_list'])for g in inv['adverts'])!=inv['all']:raise ValueError('Catalog coverage')
  ids=sorted(set(ALL19)|{n for n,s in cat.items()if s==9});src=self.db.get(SOURCE)or{}
  age=time.time()-datetime.datetime.fromisoformat(src['config_readback_at']).timestamp()if src.get('config_readback_at')else 999999
  if src.get('status')=='verified_removed2_funded3000'and 0<=age<3300 and set(map(int,src['after']))==set(ids):before=src['after'];baseline_at=src['config_readback_at'];self.s['baseline_reused_from']=SOURCE
  else:before=self.configs(ids);baseline_at=stamp()
  if {int(k)for k,c in before.items()if c['status']==9}!={n for n,s in cat.items()if s==9}:raise ValueError('Baseline/catalog active drift')
  for cid in set(ADDS.values()):
   c=before[str(cid)]
   if c['status']!=9 or c['currency']!='RUB'or c['settings']['paymentType']!='cpc'or c['settings']['placements']!=['recommendations']:raise ValueError('Approved placement/status drift')
  for n,dest in ADDS.items():
   if any(int(cid)!=dest and c['status']==9 and any(z['nmId']==n for z in c['nms'])for cid,c in before.items()):raise ValueError('Candidate active elsewhere')
  source=self.db.get(EVIDENCE)or{};q=source.get('minimum_bags',{})
  if source.get('status')!='complete'or time.time()-datetime.datetime.fromisoformat(q['observed_at']).timestamp()>7200:raise ValueError('Completed compatible minimum quote missing/expired')
  vals=[b['value']for r in q['data'].get('bids',[])if r['nm_id']==1007948812 for b in r['bids']if b['type']=='recommendation'and b['currency']=='RUB']
  if len(vals)!=1 or not 0<vals[0]<=295 or next(n for n in before['42197035']['nms']if n['nmId']==1007948812)['subject']['id']!=50:raise ValueError('Compatible category minimum changed')
  self.s['minimum_bags']=q;self.s['minimum_basis']=EVIDENCE;self.save();self.fresh('preflight')
  membership,expected,already=plans(before)
  if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600:raise ValueError('Preflight aged')
  self.s.update(before=before,before_at=baseline_at,expected=expected,already_at_target=already,planned={});self.save()
  if membership['nms']:
   self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=membership,params=None);self.save();v=self.call('/adv/v0/auction/nms','PATCH',membership,step='membership');got={z['advert_id']:z['nms']for z in v.get('nms',[])}
   if set(got)!={z['advert_id']for z in membership['nms']}:raise ValueError('Membership receipt coverage; never replay')
   for z in membership['nms']:
    if set(got[z['advert_id']]['added'])!=set(z['nms']['add'])or got[z['advert_id']]['deleted']!=[]:raise ValueError('Membership receipt mismatch; never replay')
  self.s['status']='awaiting_membership_readback';self.save();current=self.configs(ids);bids=remaining(current,expected,before);self.s.update(membership_readback=current,membership_readback_at=stamp(),membership_replays=0);self.save()
  if bids['bids']:
   self.fresh('before_bids')
   if time.time()-datetime.datetime.fromisoformat(q['observed_at']).timestamp()>7200:raise ValueError('Minimum expired; no broadened writes')
   self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=bids,params=None);self.save();self.call('/api/advert/v1/bids','PATCH',bids,step='bids');self.s['status']='awaiting_final_readback';self.save();after=self.configs(ids)
  else:after=current
  diff=[k for k in expected if project(expected[k])!=project(after[k])];self.s.update(after=after,readback_at=stamp(),unexpected_differences=diff,status='verified_all5'if not diff else'attention');self.save()
  if diff:raise ValueError('Unexpected final drift; no automatic recovery')
  self.db.put(ROOT+':verified_summary',dict(status='verified_all5',actions=ACTIONS,readback_at=self.s['readback_at'],compared_campaigns=len(expected),unexpected_differences=[],funding_writes=0,telegram=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',verified_at=self.s['readback_at']));self.db.put(ROOT+':reporting-approval',dict(actions=ACTIONS,reporting_only=True,wb_authority=False))
  reg=self.db.get('advertising:ip:execution-registry:v1')or{'records':[]}
  if not any(r.get('execution_key')==ROOT+':execution'for r in reg.get('records',[])):reg.setdefault('records',[]).append(dict(approval_key=ROOT+':reporting-approval',execution_key=ROOT+':execution',show_recent=True));self.db.put('advertising:ip:execution-registry:v1',reg)
  for a in ACTIONS:
   h=hashlib.sha256(json.dumps({k:a.get(k)for k in('campaign','nm','kind','placement','stored_bid_minor','target_bid_minor')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest();self.db.put('advertising:ip:action-once:v1:'+h,dict(status='verified',execution_key=ROOT+':execution',readback_at=self.s['readback_at']))
 def run(self):
  if self.db.get(ROOT+':execution'):raise RuntimeError('Existing execution retained; do not replay')
  self.db.put(ROOT+':approval',APPROVAL,once=True);self.guard()
  if not self.db.put(ROOT+':execution',self.s,once=True):raise RuntimeError('Already claimed')
  try:self.execute()
  except Exception as e:self.s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__)
  self.s['finished_at']=stamp();self.save();print(json.dumps({k:self.s.get(k)for k in('status','error','wb_write_attempts','readback_at')}))
if __name__=='__main__':Apply().run()