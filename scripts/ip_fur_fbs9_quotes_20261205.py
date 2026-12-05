"""Owner requested nine FBS fur economics quotes only; no price/ad writes."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:fur_fbs9:2026-12-05:v1:quotes';db=State();wb=ReadWB(db,'token_2')
NMS=[493938316,493938318,493938320,493938322,493938326,493953813,493953814,493953815,493953816]
s=dict(status='reading',started_at=stamp(),wb_writes=0,telegram=0);deadline=time.time()+5400
def call(label,host,path,method='GET',params=None,body=None):
 allowed={('GET','common-api.wildberries.ru','/api/v1/tariffs/commission'),('GET','common-api.wildberries.ru','/api/v1/tariffs/box'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')}
 if (method,host,path)not in allowed:raise PermissionError('Read-only exact quotes')
 key='wb-pause:'+hashlib.sha256((wb.token+host+path).encode()).hexdigest()
 for attempt in range(3):
  until=float((db.get(key)or{}).get('until',0))
  if until>deadline:raise RuntimeError('Cooldown outside bounded read')
  while until>time.time():
   s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());db.put(ROOT,s);time.sleep(min(25,max(.1,until-time.time())))
  r=requests.request(method,'https://'+host+path,headers={'Authorization':wb.token},params=params,json=body,timeout=(10,70),allow_redirects=False)
  raw=r.headers.get('X-Ratelimit-Retry')or r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=0
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  if r.status_code==429 or r.headers.get('X-Ratelimit-Remaining')=='0':db.put(key,dict(until=time.time()+max(3,delay)+5,basis='provider_header'))
  if r.status_code==429:continue
  if not r.ok:raise RuntimeError('WB quote HTTP'+str(r.status_code)+' '+path)
  d=r.json()
  if label=='commission':d={'report':[x for x in d['report']if x['subjectID']in[57,255]]}
  if label=='box':d={'response':{'data':{**d['response']['data'],'warehouseList':[x for x in d['response']['data']['warehouseList']if 'Свой склад' in x['warehouseName']]}}}
  s[label]=dict(data=d,observed_at=stamp());db.put(ROOT,s);return
 raise RuntimeError('Bounded retry exhausted')
if db.get(ROOT):raise SystemExit('Existing quote retained')
if not db.put(ROOT,s,once=True):raise SystemExit('Already claimed')
try:
 wb.identity()
 call('commission','common-api.wildberries.ru','/api/v1/tariffs/commission',params={'locale':'ru'})
 call('box','common-api.wildberries.ru','/api/v1/tariffs/box',params={'date':'2026-12-05'})
 call('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':NMS})
 s.update(status='complete',finished_at=stamp());db.put(ROOT,s)
except Exception as e:s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError))else type(e).__name__);db.put(ROOT,s);raise
print(json.dumps({'status':s['status'],'wb_writes':0}))
