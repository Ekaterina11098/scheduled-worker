"""Owner-approved exact six PNG actions. No funding, status, other campaign or Telegram writes."""
import sys,json,time,datetime,copy,hashlib,requests
sys.path.insert(0,'scripts')
from ip_apply_png7_20261202 import Runner as Base,project
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:apply_review6:2026-12-06:v1'
SOURCE='ip_agent:sku_review:2026-12-06:v1:read';HOST='advert-api.wildberries.ru'
APPROVAL=json.loads("{\"status\":\"approved\",\"cabinet\":\"token_2\",\"png_sha256\":\"386e1982a4a66afe97e0cb36e2fcf56c5c7bc7a7b170ef3c6011c3d6d97f87ea\",\"actions\":[{\"kind\":\"remove\",\"campaign\":42215512,\"nm\":190450223,\"sku\":\"123-EmraBag-black\"},{\"kind\":\"remove\",\"campaign\":42197457,\"nm\":348746610,\"sku\":\"305-DorothyBag-milky\"},{\"kind\":\"lower_bid\",\"campaign\":36514081,\"nm\":453910159,\"sku\":\"40-2belts115-brown\",\"placement\":\"search\",\"stored_bid_minor\":139,\"target_bid_minor\":133},{\"kind\":\"raise_bid\",\"campaign\":42197035,\"nm\":1007948812,\"sku\":\"61-NoelBag-beige\",\"placement\":\"recommendations\",\"stored_bid_minor\":295,\"target_bid_minor\":309},{\"kind\":\"add\",\"campaign\":42215760,\"nm\":320251605,\"sku\":\"143-ReginaBag-black\",\"placement\":\"recommendations\",\"target_bid_minor\":295},{\"kind\":\"add\",\"campaign\":42215760,\"nm\":264715239,\"sku\":\"047-NoelBag-darkred\",\"placement\":\"recommendations\",\"target_bid_minor\":295}],\"budgets\":false,\"status_changes\":false,\"telegram\":false,\"owner_instruction\":\"Делай все6действий изPNG;остальныеРКибюджетынеменять;послепроверитьWBreadback\",\"expires_at\":\"2026-12-06T20:59:59+00:00\"}")
ADD=[320251605,264715239];REMOVE={42215512:[190450223],42197457:[348746610]}
NAMES={a['nm']:a['sku']for a in APPROVAL['actions']}
ALL19=[35654841,36514081,37155100,37363108,37757330,39410834,39483230,39634287,40192945,40428505,40428689,41519685,41519741,42139004,42197035,42197457,42215512,42215760,42292485]
def plans(before):
 membership=[];bids=[];expected=copy.deepcopy(before);already=[]
 for cid,nms in REMOVE.items():
  have={n['nmId']for n in before[str(cid)]['nms']};deletes=[n for n in nms if n in have]
  if deletes:membership.append({'advert_id':cid,'nms':{'add':[],'delete':deletes}})
  for n in nms:
   if n not in have:already.append(dict(kind='remove',campaign=cid,nm=n))
  expected[str(cid)]['nms']=[n for n in expected[str(cid)]['nms']if n['nmId']not in nms]
 dest=before['42215760'];have={n['nmId']:n for n in dest['nms']};adds=[n for n in ADD if n not in have]
 if len(dest['nms'])+len(adds)>50:raise ValueError('Destination full')
 if adds:membership.append({'advert_id':42215760,'nms':{'add':adds,'delete':[]}})
 for a in APPROVAL['actions']:
  if a['kind']in ('lower_bid','raise_bid'):
   c=before[str(a['campaign'])];n=next((n for n in c['nms']if n['nmId']==a['nm']),None)
   if not n or n['bids']not in([{'type':a['placement'],'value':a['stored_bid_minor']}],[{'type':a['placement'],'value':a['target_bid_minor']}]):raise ValueError('Approved old/target bid state changed')
   if n['bids']==[{'type':a['placement'],'value':a['target_bid_minor']}]:already.append(a)
   else:bids.append({'advert_id':a['campaign'],'nm_bids':[{'nm_id':a['nm'],'placement':a['placement'],'bid_kopecks':a['target_bid_minor']}]})
   next(n for n in expected[str(a['campaign'])]['nms']if n['nmId']==a['nm'])['bids']=[{'type':a['placement'],'value':a['target_bid_minor']}]
 new_bids=[]
 for n in ADD:
  if n in have:
   if have[n]['bids']!=[{'type':'recommendations','value':295}]:raise ValueError('Existing addition bid changed')
   already.append(dict(kind='add',campaign=42215760,nm=n))
  else:
   expected['42215760']['nms'].append(dict(nmId=n,subject=copy.deepcopy(dest['nms'][0]['subject']),bids=[dict(type='recommendations',value=295)]))
   new_bids.append({'nm_id':n,'placement':'recommendations','bid_kopecks':295})
 if new_bids:bids.append({'advert_id':42215760,'nm_bids':new_bids})
 return {'nms':membership},{'bids':bids},expected,already
def validate(before,active,stock):
 if {int(k)for k,c in before.items()if c['status']==9}!=set(active):raise ValueError('Active catalogue/baseline mismatch')
 for cid,place in [(36514081,'search'),(42197035,'recommendations'),(42197457,'recommendations'),(42215512,'recommendations'),(42215760,'recommendations')]:
  c=before[str(cid)]
  if c['status']!=9 or c['currency']!='RUB'or c['settings']['paymentType']!='cpc'or c['settings']['placements']!=[place]:raise ValueError('Approved placement/status/currency changed')
 for n in REMOVE[42215512]+REMOVE[42197457]:
  if stock[n]['stocks']['wb']!=0 or stock[n]['stocks']['mp']!=0:raise ValueError('Removal stock no longer zero')
 for n in ADD+[453910159,1007948812]:
  if stock[n]['stocks']['wb']<=0:raise ValueError('Action FBO exhausted')
 for n,name in NAMES.items():
  if stock[n]['vendorCode'].casefold()!=name.casefold():raise ValueError('SKU identity changed')
 for cid,c in before.items():
  if int(cid)!=42215760 and c['status']==9 and set(ADD)&{n['nmId']for n in c['nms']}:raise ValueError('Candidate active elsewhere')
class Apply(Base):
 def __init__(self):
  self.db=State();self.wb=ReadWB(self.db,'token_2');self.deadline=time.time()+4*3600
  self.wb.READS=set(self.wb.READS)|{('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')}
  self.s=dict(status='preflight',steps={},wb_write_attempts=0,budget_requests=0,telegram_sends=0,started_at=stamp())
 def guard(self):
  if self.db.get(ROOT+':approval')!=APPROVAL or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(APPROVAL['expires_at']):raise PermissionError('Exact six-action approval changed/expired')
 def save(self):self.db.put(ROOT+':execution',self.s)
 def call(self,path,method='GET',body=None,params=None,step=None):
  if(method,path)not in({('PATCH','/adv/v0/auction/nms'),('PATCH','/api/advert/v1/bids')}if step else{('GET','/api/advert/v3/adverts')}):raise PermissionError('No funding/start/stop/status/other writes')
  if step:
   if step not in('membership','bids')or body!=self.s['planned'][step]['body']:raise PermissionError('Exact precomputed payload only')
  value=super().call(path,method,body,params,step)
  if path=='/api/advert/v3/adverts':
   key='wb-pause:'+hashlib.sha256((self.wb.token+HOST+path).encode()).hexdigest();old=float((self.db.get(key)or{}).get('until',0))
   self.db.put(key,dict(until=max(old,time.time()+3605),basis='documented shared V3 interval'))
  return value
 def read(self,label,host,path,method='GET',params=None,body=None):
  allowed={('GET',HOST,'/adv/v1/promotion/count'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter'),('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products')}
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
  self.guard();self.wb.identity();src=self.db.get(SOURCE)or{}
  if src.get('status')!='complete':raise ValueError('Completed proposal source missing')
  before={str(c['advertId']):c for c in src['configs']['data']['adverts']};baseline_at=src['configs']['observed_at']
  # Category/placement/payment minimum quotes already fetched today; never re-collect completed minima.
  for label,typ,value in [('minimum_51_36514081','search',133),('minimum_50_42197035','recommendation',295)]:
   q=src[label];vals=[b['value']for r in q['data']['bids']for b in r['bids']if b['type']==typ and b['currency']=='RUB']
   if vals!=[value]or time.time()-datetime.datetime.fromisoformat(q['observed_at']).timestamp()>7200:raise ValueError('Approved minimum quote expired/changed')
  pr=self.read('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':ADD})
  ps={p['nmID']:p for p in pr['data']['listGoods']}
  if set(ps)!=set(ADD):raise ValueError('Price coverage')
  st=self.read('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-06','end':'2026-12-06'},'pastPeriod':{'start':'2026-12-05','end':'2026-12-05'},'nmIds':sorted(NAMES),'skipDeletedNm':False,'limit':1000,'offset':0})
  stock={p['product']['nmId']:p['product']for p in st['data']['products']}
  if set(stock)!=set(NAMES):raise ValueError('Stock scope')
  economics={}
  for n,cost,log,storage in [(320251605,1889.3156670341787,267,37.23),(264715239,854.1075914634146,150,12.48)]:
   p=ps[n]
   if p['currencyIsoCode4217']!='RUB'or p['vendorCode'].casefold()!=NAMES[n].casefold():raise ValueError('Price identity/currency')
   price=min(z.get('clubDiscountedPrice',z['discountedPrice'])for z in p['sizes']);res=price*.335-cost-2*log-storage
   if res<=0:raise ValueError('Conditional5% scenario no longer supports addition')
   economics[str(n)]=dict(price=price,conditional_after_ads=round(res,2),not_expected_profit=True)
  inv=self.read('inventory',HOST,'/adv/v1/promotion/count')
  catalog=[(g['status'],x['advertId'])for g in inv['adverts']for x in g['advert_list']]
  if len(catalog)!=inv['all']or len({n for st,n in catalog})!=inv['all']:raise ValueError('Full catalogue coverage')
  active=sorted(n for status,n in catalog if status==9)
  age=time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()
  if not 0<=age<=3600:
   before=self.configs(ALL19);baseline_at=stamp()
  else:self.s['baseline_reused_from']=SOURCE;self.s['baseline_reuse_age_seconds']=round(age)
  validate(before,active,stock)
  membership,bids,expected,already=plans(before)
  if time.time()-datetime.datetime.fromisoformat(baseline_at).timestamp()>3600 or any(time.time()-datetime.datetime.fromisoformat(self.s[k]['observed_at']).timestamp()>1800 for k in ('stock','prices')):raise ValueError('Preflight aged; no writes')
  self.s.update(before=before,before_at=baseline_at,stock_validated=stock,economics=economics,already_at_target=already,expected=expected,planned={});self.save()
  if membership['nms']:
   self.s['planned']['membership']=dict(path='/adv/v0/auction/nms',body=membership,params=None);self.save()
   v=self.call('/adv/v0/auction/nms','PATCH',membership,step='membership')
   actual={x['advert_id']:x['nms']for x in v.get('nms',[])}
   if set(actual)!={x['advert_id']for x in membership['nms']}:raise ValueError('Membership receipt coverage; never replay')
   for x in membership['nms']:
    got=actual[x['advert_id']]
    if set(got['added'])!=set(x['nms']['add'])or set(got['deleted'])!=set(x['nms']['delete']):raise ValueError('Membership receipt mismatch; never replay')
  if bids['bids']:
   self.s['planned']['bids']=dict(path='/api/advert/v1/bids',body=bids,params=None);self.save()
   self.call('/api/advert/v1/bids','PATCH',bids,step='bids')
  self.s['status']='awaiting_readback';self.save()
  after=self.configs(sorted(set(ALL19)|set(map(int,before))));differences=[k for k in expected if project(expected[k])!=project(after[k])]
  self.s.update(after=after,readback_at=stamp(),unexpected_differences=differences,status='verified_all6'if not differences else'attention');self.save()
  if differences:raise ValueError('WB readback differs from exact expected scope; no automatic recovery')
  self.db.put(ROOT+':verified_summary',dict(status='verified_all6',actions=APPROVAL['actions'],readback_at=self.s['readback_at'],compared_campaigns=len(expected),read_campaigns=len(after),unexpected_differences=[],budgets_changed=False,status_changes_requested=False,telegram=0))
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
