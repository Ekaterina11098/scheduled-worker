"""Read-only current scope/bids/minima/stock/prices for owner SKU review. No WB mutations."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:sku_review:2026-12-06:v1:read';HOST='advert-api.wildberries.ru'
db=State();wb=ReadWB(db,'token_2');s=dict(status='reading',started_at=stamp(),wb_writes=0,telegram=0,source_calls=0);deadline=time.time()+5400
def save():db.put(ROOT,s)
def call(label,host,path,method='GET',params=None,body=None):
 allowed={('GET',HOST,'/adv/v1/promotion/count'),('GET',HOST,'/api/advert/v3/adverts'),('POST',HOST,'/api/advert/v1/bids/min'),('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')}
 if(method,host,path)not in allowed:raise PermissionError('Read-only endpoints only')
 key='wb-pause:'+hashlib.sha256((wb.token+host+path).encode()).hexdigest()
 for attempt in range(3):
  until=float((db.get(key)or{}).get('until',0))
  if host=='discounts-prices-api.wildberries.ru':until=max(until,float((db.get('wb-price-category:token_2:until')or{}).get('until',0)))
  if until>deadline:raise RuntimeError('Bounded cooldown exceeded')
  while until>time.time():
   s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat(),wait_endpoint=path);save();time.sleep(min(25,max(.1,until-time.time())))
  s['source_calls']+=1;save()
  r=requests.request(method,'https://'+host+path,headers={'Authorization':wb.token},params=params,json=body,timeout=(10,70),allow_redirects=False)
  raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=0
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  floor=3605 if path=='/api/advert/v3/adverts' else 905 if host=='discounts-prices-api.wildberries.ru' else 0
  if floor or r.status_code==429 or r.headers.get('X-Ratelimit-Remaining')=='0':db.put(key,dict(until=time.time()+max(floor,delay,3)+5,basis='provider_header_and_documented_interval'))
  if host=='discounts-prices-api.wildberries.ru':db.put('wb-price-category:token_2:until',dict(until=time.time()+max(905,delay)+5,basis='shared_price_category'))
  if r.status_code==429:continue
  data=r.json()if r.content else{}
  s[label]=dict(http=r.status_code,data=data,observed_at=stamp());save()
  if not r.ok:raise RuntimeError('Read HTTP'+str(r.status_code)+' '+path)
  return data
 raise RuntimeError('Bounded429retry exhausted')
if db.get(ROOT):raise SystemExit('Existing read retained, no duplicate')
if not db.put(ROOT,s,once=True):raise SystemExit('Already claimed')
try:
 wb.identity()
 inv=call('inventory',HOST,'/adv/v1/promotion/count')
 ids=sorted({x['advertId']for g in inv.get('adverts',[])if g['status']==9 for x in g.get('advert_list',[])})
 s['active_ids']=ids;save()
 conf=call('configs',HOST,'/api/advert/v3/adverts',params={'ids':','.join(map(str,ids))})['adverts']
 if {x['id']for x in conf}!=set(ids)or any(x['status']!=9 or x['currency']!='RUB'for x in conf):raise ValueError('Active coverage/currency mismatch')
 nms=sorted({x['nm_settings'][i]['nm_id']for x in conf for i in range(len(x['nm_settings']))})
 # Existing full saved source provides candidates with own demand and FBO.
 src=db.get('advertising:ip:scheduled_source:v1:2026-12-06:morning')or{}
 raw=db.db('GET','analytics_snapshots',{'id':'eq.23986','select':'payload'})[0]['payload'][0]['data']['data']['data']
 by={}
 for x in raw:
  if x['nm_id']in by:continue
  by[x['nm_id']]=x
 candidates=sorted([n for n,x in by.items()if x.get('stock_api_stock_count',0)>0 and x.get('orders_count',0)>0 and x.get('subject_id')==50 and n not in nms])
 s['candidate_nms']=candidates;s['current_nms']=nms;save()
 wanted=sorted(set(nms+candidates))
 call('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-06','end':'2026-12-06'},'pastPeriod':{'start':'2026-12-05','end':'2026-12-05'},'nmIds':wanted,'skipDeletedNm':False,'limit':1000,'offset':0})
 call('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':wanted})
 groups={}
 for c in conf:
  for x in c['nm_settings']:
   sub=x['subject']['id'];placements=tuple(k for k in ('search','recommendations')if c['settings']['placements'].get(k,False))
   group=(sub,c['settings']['payment_type'],placements)
   groups.setdefault(group,(c['id'],x['nm_id']))
 for (sub,pay,places),(cid,nm)in groups.items():
  call('minimum_'+str(sub)+'_'+str(cid),HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':cid,'nm_ids':[nm],'payment_type':pay,'placement_types':['recommendation'if p=='recommendations'else p for p in places]})
 s.update(status='complete',finished_at=stamp());save()
except Exception as e:s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError,KeyError))else type(e).__name__,finished_at=stamp());save()
print(json.dumps({k:s.get(k)for k in('status','source_calls','error','wb_writes')}))
