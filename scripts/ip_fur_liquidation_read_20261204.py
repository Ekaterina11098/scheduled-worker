"""Addressed owner-requested fur liquidation plan evidence. Read-only WB, no funding/TG."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:fur_liquidation_plan:2026-12-04:v1:read';HOST='advert-api.wildberries.ru'
NMS=[997991776,997991777,997991778,493938316,493953809,493953813,493953815]
db=State();wb=ReadWB(db,'token_2');s=dict(status='reading',started_at=stamp(),wb_writes=0,telegram=0,source_calls=0);deadline=time.time()+5400
def save():db.put(ROOT,s)
def call(label,host,path,method='GET',params=None,body=None):
 allowed={('GET',HOST,'/adv/v1/promotion/count'),('GET',HOST,'/api/advert/v3/adverts'),('POST',HOST,'/api/advert/v1/bids/min'),('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')}
 if (method,host,path)not in allowed:raise PermissionError('Read-only boundary')
 key='wb-pause:'+hashlib.sha256((wb.token+host+path).encode()).hexdigest()
 for attempt in range(3):
  until=float((db.get(key)or{}).get('until',0))
  if until>deadline:raise RuntimeError('Cooldown outside bounded plan read')
  while until>time.time():
   s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat(),wait_endpoint=path);save();time.sleep(min(25,max(.1,until-time.time())))
  s['source_calls']+=1;save()
  r=requests.request(method,'https://'+host+path,headers={'Authorization':wb.token},params=params,json=body,timeout=(10,70),allow_redirects=False)
  try:data=r.json()if r.content else{}
  except ValueError:data={'unparseable':True}
  raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=0
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  if r.status_code==429 or r.headers.get('X-Ratelimit-Remaining')=='0':db.put(key,dict(until=time.time()+max(3,delay)+5,basis='provider_header'))
  if r.status_code==429:continue
  s[label]=dict(data=data,http=r.status_code,observed_at=stamp());save()
  if not r.ok or data.get('unparseable'):raise RuntimeError('WB read HTTP'+str(r.status_code)+' '+path)
  return data
 raise RuntimeError('Bounded429retry exhausted')
if db.get(ROOT):raise SystemExit('Existing addressed read retained; no duplicate run')
if not db.put(ROOT,s,once=True):raise SystemExit('Already claimed')
try:
 wb.identity()
 inv=call('catalog',HOST,'/adv/v1/promotion/count')
 active=sorted({x['advertId']for g in inv.get('adverts',[])if g['status']==9 for x in g.get('advert_list',[])})
 ids=sorted(set(active)|{42292485,40192945,41519685})
 if len(ids)>50:raise ValueError('Configuration scope bound')
 cfg=call('configs',HOST,'/api/advert/v3/adverts',params={'advertIds':','.join(map(str,ids))})
 if cfg.get('next')or {x['advertId']for x in cfg['adverts']}!=set(ids):raise ValueError('Configuration coverage')
 s['active_ids']=active;save()
 call('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-04','end':'2026-12-04'},'pastPeriod':{'start':'2026-12-03','end':'2026-12-03'},'nmIds':NMS,'skipDeletedNm':False,'limit':1000,'offset':0})
 call('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':NMS})
 call('minimum_manishki',HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':42292485,'nm_ids':[997991776,997991777],'payment_type':'cpc','placement_types':['search','recommendation']})
 s.update(status='complete',finished_at=stamp());save()
except Exception as e:s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__,finished_at=stamp());save()
print(json.dumps({k:s.get(k)for k in('status','source_calls','error','wb_writes')}))

