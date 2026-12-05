"""Exact separately approved additions after live stock read; no funding/status/TG."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,validate,project,stamp
from ooo_composition_review import observe
TASK='ooo_agent:owner_add2:2026-12-05:v1'
MH='e40d2fc9495e7fbbe3d688626c0b82ffdeaaa51b36e68cb71b877ab5925aaa3a'
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(TASK+':')or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def approve(a):
 m=a['manifest'];validate(m)
 if a.get('status')!='approved'or digest(m)!=MH or a.get('manifest_sha256')!=MH or any(a.get(k)is not False for k in('telegram_allowed','funding_allowed','status_changes_allowed'))or a.get('stock_check_required')is not True or m['topups']or m['other_changes']:raise Stop('Exact owner approval required')
 actions=m['actions']
 if len(actions)!=2 or len({x['cid']for x in actions})!=1 or len({x['nm']for x in actions})!=2 or any(x['kind']!='add_sku'or x['placement']!='recommendations'or x['to_minor']!=325 for x in actions):raise Stop('Exact two additions only')
 return m
def scope(s,method,path,body,params,cid,ids):
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':str(cid)}and body is None:return
 if(method,path)==('PATCH','/adv/v0/auction/nms'):
  expected={'nms':[{'advert_id':int(k),'nms':v}for k,v in sorted(s['members'].items())]}
  if body==expected and params is None and all(not x['nms']['delete']and set(x['nms']['add'])<=ids and x['advert_id']==cid for x in body['nms']):return
 if(method,path)==('PATCH','/api/advert/v1/bids'):
  expected={'bids':[{'advert_id':int(k),'nm_bids':v}for k,v in sorted(s['bids'].items())]}
  if body==expected and params is None and all(x['advert_id']==cid and all(n['nm_id']in ids and n['placement']=='recommendations'and n['bid_kopecks']==325 for n in x['nm_bids'])for x in body['bids']):return
 raise Stop('Outside exact additions/bids; funding/status/other SKU forbidden')
def stock_rows(value,ids):
 rows=value['data']['products']
 if {r['product']['nmId']for r in rows}!=ids or len(rows)!=len(ids):raise Stop('Live stock read coverage incomplete')
 out={}
 for r in rows:
  p=r['product'];v=p['stocks'];wb=v.get('wb');mp=v.get('mp')
  if type(wb)is not int or type(mp)is not int or min(wb,mp)<0 or wb+mp<1:raise Stop('No confirmed saleable stock for approved SKU')
  if p.get('subjectId')!=50:raise Stop('Approved bag category differs')
  out[str(p['nmId'])]={'article':p['vendorCode'],'wb':wb,'fbs_reported_by_wb':mp}
 return out
def run():
 db=DB();a=db.get(TASK+':authorization')or{};m=approve(a);cid=m['actions'][0]['cid'];ids={x['nm']for x in m['actions']};s=db.get(TASK+':execution')
 if s and s.get('status')=='verified':print('Already verified; no repeated writes');return
 if s and s.get('status')=='attention':raise Stop('Existing attention retained; read-only reconciliation required')
 if not s:s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':MH,'funding_calls':0,'status_write_calls':0,'telegram_calls':0,'model_calls':0};db.once(TASK+':execution',s)
 def save():
  s['wb_writes']=sum(x.get('status')=='accepted'for x in s['steps'].values());db.update(TASK+':execution',s)
 def guard():
  if db.get(TASK+':authorization')!=a or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(a['expires_at']):raise Stop('Approval changed or expired')
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(s,method,path,kw.get('json'),kw.get('params'),cid,ids)
  if method=='PATCH':guard()
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 def stocks():
  host='seller-analytics-api.wildberries.ru';path='/api/analytics/v3/sales-funnel/products';pause='wb-pause:'+hashlib.sha256((ex.token+host+path).encode()).hexdigest();until=float((db.get(pause)or{}).get('until',0))
  if until>time.time():s.update(resume_after=until,waiting_path=path);save();raise Deferred()
  today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).date();yesterday=today-datetime.timedelta(days=1)
  body={'selectedPeriod':{'start':str(today),'end':str(today)},'pastPeriod':{'start':str(yesterday),'end':str(yesterday)},'nmIds':sorted(ids),'skipDeletedNm':False,'limit':1000,'offset':0}
  r=requests.post('https://'+host+path,json=body,headers={'Authorization':ex.token},timeout=(10,90),allow_redirects=False)
  raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=60
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(pause,{'until':max(until,time.time()+max(delay,60)+3),'basis':'provider_header'})
  if r.status_code==429:s.update(resume_after=time.time()+max(delay,60)+3,waiting_path=path);save();raise Deferred()
  if r.status_code!=200:raise Stop('Live stock read rejected HTTP'+str(r.status_code))
  rows=stock_rows(r.json(),ids);s.update(stock_before=rows,stock_observed_at=stamp());save()
 while time.time()<deadline:
  try:
   guard()
   if not s.get('steps')or all(v.get('status')=='rejected_429'for v in s['steps'].values()):
    if not s.get('stock_observed_at')or time.time()-datetime.datetime.fromisoformat(s['stock_observed_at']).timestamp()>900:stocks()
    if not s.get('before')or time.time()-datetime.datetime.fromisoformat(s['baseline_observed_at']).timestamp()>900:
     before=ex.configs(s,save,[cid]);c=before[str(cid)]
     if c['settings']['placements']!={'search':False,'recommendations':True}:raise Stop('Recommendations-only campaign required')
     if any(n['nm_id']in ids and n['bids_kopecks']['recommendations']!=325 for n in c['nm_settings']):raise Stop('Existing candidate bid differs; reconcile before mutation')
     s.update(ex.prepare(m,before),before=before,baseline_observed_at=stamp());save()
   if s['members']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':int(k),'nms':v}for k,v in sorted(s['members'].items())]},step='add_two_approved_skus')
   if s['bids']:ex.call(s,save,'PATCH','/api/advert/v1/bids',{'bids':[{'advert_id':int(k),'nm_bids':v}for k,v in sorted(s['bids'].items())]},step='two_recommendations_325')
   after=ex.configs(s,save,[cid]);ex.verify(s,after)
   if after[str(cid)]['settings']['placements']!={'search':False,'recommendations':True}or after[str(cid)]['status']!=s['before'][str(cid)]['status']:raise Stop('Placement/status drift')
   for n in ids:
    row=next(x for x in after[str(cid)]['nm_settings']if x['nm_id']==n)
    if row['bids_kopecks']['recommendations']!=325:raise Stop('Exact bid readback differs')
   s.update(status='verified',after=after,verified_at=stamp())
   for k in('resume_after','waiting_path','safe_error'):s.pop(k,None)
   save();key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   print('Live stocks checked; exact additions and325recommendations verified; zero funding/status/TG');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':run()

