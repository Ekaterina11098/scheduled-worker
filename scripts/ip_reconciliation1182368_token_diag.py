"""Read-only token permissions diagnostic; never serialize token or credential identifiers."""
import sys,os,base64,json,time,datetime,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
K='ip_agent:reconciliation1182368:2026-12-16:v1:token_diagnostic'
db=State();wb=ReadWB(db,'token_2');wb.identity()
if db.get(K):raise RuntimeError('Existing diagnostic retained')
c=json.loads(base64.urlsafe_b64decode(wb.token.split('.')[1]+'==='));mask=int(c.get('s',0))
s=dict(status='reading',observed_at=stamp(),claims=dict(type_acc=c.get('acc'),finance=bool(mask&(1<<13)),documents=bool(mask&(1<<12)),statistics=bool(mask&(1<<5)),read_only=bool(mask&(1<<30)),test=c.get('t'),expires_at=datetime.datetime.fromtimestamp(c['exp'],datetime.timezone.utc).isoformat(),expired=c['exp']<=time.time(),seller_matches=c.get('sid')=='d3b8034d-e0a3-4016-a742-8bae48dc5a16'),results={},wb_writes=0,telegram=0)
db.put(K,s,once=True)
for label,host,path,method,params,body in [('finance','finance-api.wildberries.ru','/api/finance/v1/sales-reports/list','POST',None,dict(dateFrom='2026-01-01',dateTo='2026-10-31T23:59:59',limit=1,offset=0,period='weekly')),('documents','documents-api.wildberries.ru','/api/v1/documents/list','GET',dict(beginTime='2026-01-01',endTime='2026-11-01',limit=1,offset=0,locale='ru'),None)]:
 try:
  r=requests.request(method,'https://'+host+path,headers={'Authorization':wb.token},params=params,json=body,timeout=(10,60),allow_redirects=False)
  try:d=r.json()
  except ValueError:d={}
  safe={k:str(d[k])[:800] for k in ('title','detail','message','error','status','statusText','origin','requestId','code')if isinstance(d,dict)and k in d}
  s['results'][label]=dict(http=r.status_code,error_body=safe,observed_at=stamp(),retry_after=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry'))
 except Exception as e:s['results'][label]=dict(error=type(e).__name__)
 db.put(K,s);time.sleep(2)
s['status']='complete';db.put(K,s);print(json.dumps(dict(status='complete',claims=s['claims'],results=s['results'],wb_writes=0)))
