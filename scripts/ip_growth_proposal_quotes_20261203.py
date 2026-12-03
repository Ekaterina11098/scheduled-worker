"""Owner-requested proposal evidence only. Exact read-only WB endpoints, no mutations."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:growth_proposal:2026-12-03:v1:quotes_only_v3';HOST='advert-api.wildberries.ru'
NMS=[223390635,366129708,347592716,310032166,876583370]
db=State();wb=ReadWB(db,'token_2');s=dict(status='reading',started_at=stamp(),wb_writes=0,telegram=0,source_calls=0);deadline=time.time()+5400
def save():db.put(ROOT,s)
def call(label,host,path,method='GET',params=None,body=None):
 allowed={('GET',HOST,'/adv/v1/promotion/count'),('POST',HOST,'/api/advert/v2/budget'),('GET',HOST,'/api/advert/v1/config'),('POST',HOST,'/api/advert/v1/bids/min'),('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')}
 if (method,host,path)not in allowed:raise PermissionError('Read-only endpoint boundary')
 key='wb-pause:'+hashlib.sha256((wb.token+host+path).encode()).hexdigest()
 for attempt in range(3):
  until=float((db.get(key)or{}).get('until',0))
  if until>deadline:raise RuntimeError('Bounded cooldown exceeded')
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
  s[label]=dict(http=r.status_code,data=data,observed_at=stamp());save()
  if not r.ok or data.get('unparseable'):raise RuntimeError('Read HTTP'+str(r.status_code)+' '+path)
  return data
 raise RuntimeError('Bounded429retry exhausted')
if db.get(ROOT):raise SystemExit('Existing read retained, no duplicate run')
if not db.put(ROOT,s,once=True):raise SystemExit('Already claimed')
try:
 wb.identity()
 previous=db.get('ip_agent:growth_proposal:2026-12-03:v1:read_missing_v2')
 if not previous or any(previous.get(k,{}).get('http')!=200 for k in ('stock','prices','catalog','budgets','budget_42215760')):raise ValueError('Saved source stages missing')
 for k in ('stock','prices','catalog','budgets','budget_42215760'):s[k]=previous[k]
 s['optional_config_error']=previous.get('config');save()
 # Actual existing umbrella member in archived campaign; never create a campaign to obtain a quote.
 for label,body in [('minimum_bags',{'advert_id':42215760,'nm_ids':[820379071],'payment_type':'cpc','placement_types':['recommendation']}),('minimum_umbrella',{'advert_id':35654841,'nm_ids':[223390635],'payment_type':'cpc','placement_types':['search','recommendation']})]:
  try:call(label,HOST,'/api/advert/v1/bids/min','POST',body=body)
  except (RuntimeError,ValueError) as e:s.setdefault('stage_errors',{})[label]=str(e);save()
 if s.get('stage_errors'):raise ValueError('One or more minimum stages unavailable; saved successful stages retained')
 s.update(status='complete',finished_at=stamp());save()
except Exception as e:s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__,finished_at=stamp());save()
print(json.dumps({k:s.get(k)for k in('status','source_calls','error','wb_writes')}))

