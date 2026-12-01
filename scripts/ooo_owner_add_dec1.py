"""One exact owner-approved addition package; no funding, starts or Telegram."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,validate,stamp
from ooo_composition_review import observe
from ooo_wb_config_cache import statuses,reusable
TASK='ooo_agent:owner_add:2026-12-01:v1'
PAIRS={(40385586,1124312586),(42217557,863222653),(42217557,851316021)}
IDS=[40385586,42217557]
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(TASK+':')or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def approve(a):
 m=a['manifest'];validate(m)
 if a.get('status')!='approved'or a.get('telegram_allowed')is not False or m.get('topups')!=[]or m.get('other_changes')!=[]or digest(m)!=a['manifest_sha256']:raise Stop('Exact private authorization missing')
 if len(m['actions'])!=3 or {(x['cid'],x['nm'])for x in m['actions']}!=PAIRS or any(x['kind']!='add_sku'or x['placement']!='recommendations'or x['to_minor']!=325 for x in m['actions']):raise Stop('Package differs from exact owner request')
 return m
def scope(s,method,path,body,params):
 if(method,path)==('GET','/adv/v1/promotion/count')and body is None and params is None:return
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':','.join(map(str,IDS))}:return
 if(method,path)==('POST','/api/advert/v2/budget')and body=={'advertIds':IDS}:return
 if(method,path)==('PATCH','/adv/v0/auction/nms')and body=={'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items())]} and all(not v['delete']for v in s['members'].values()):return
 if(method,path)==('PATCH','/api/advert/v1/bids')and body=={'bids':[{'advert_id':int(cid),'nm_bids':v}for cid,v in sorted(s['bids'].items())]}:return
 raise Stop('Endpoint or mutation outside exact additions')
def run():
 db=DB();auth=db.get(TASK+':authorization')or{};manifest=approve(auth);s=db.get(TASK+':execution')
 if s and s.get('status')=='verified':print('Already verified; no replay');return
 if s and s.get('status')=='attention':raise Stop('Attention retained; no blind continuation')
 if not s:
  s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':digest(manifest),'telegram_calls':0,'model_calls':0};db.once(TASK+':execution',s)
 def save():db.update(TASK+':execution',s)
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(s,method,path,kw.get('json'),kw.get('params'))
  if method=='PATCH'and(db.get(TASK+':authorization')!=auth or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(auth['expires_at'])):raise Stop('Approval changed or expired')
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 while time.time()<deadline:
  try:
   if not s.get('before'):
    source=db.get(TASK+':baseline')or{};before=source.get('configurations',{})
    path='/adv/v1/promotion/count';pause='wb-pause:'+hashlib.sha256((ex.token+'advert-api.wildberries.ru'+path).encode()).hexdigest()
    until=float((db.get(pause)or{}).get('until',0))
    if until>time.time():s.update(resume_after=until,waiting_path=path);save();raise Deferred()
    r=ex.request('GET','https://advert-api.wildberries.ru'+path,headers={'Authorization':ex.token},json=None,params=None,timeout=(10,60),allow_redirects=False)
    raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
    try:delay=float(raw or 0)
    except ValueError:delay=0
    if delay>time.time()-86400:delay=max(0,delay-time.time())
    if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):
     until=max(until,time.time()+max(delay,60)+3);db.put(pause,{'until':until,'basis':'provider_header'})
    if r.status_code==429:s.update(resume_after=until,waiting_path=path);save();raise Deferred()
    if r.status_code!=200:raise Stop('Current campaign status read rejected')
    current=statuses(r.json());s['current_statuses']={str(cid):current.get(str(cid))for cid in IDS};s['statuses_observed_at']=stamp();save()
    valid=set(before)==set(map(str,IDS))and all(reusable({'status':'verified_read','observed_at':source['observed_at'],'configuration':before[str(cid)]},current.get(str(cid)))for cid in IDS)
    if not valid:before=ex.configs(s,save,IDS)
    for c in before.values():
     if c['status']!=9 or c['settings']['placements']!={'search':False,'recommendations':True}:raise Stop('Destination must be active recommendations only')
    s.update(ex.prepare(manifest,before),before=before,baseline_observed_at=stamp());save()
   if not s.get('budgets_before'):
    budget=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':IDS})
    from ooo_report_executor import verify_budgets
    verify_budgets(budget,IDS)
    if any(v['total']<=0 for v in budget['adverts']):raise Stop('Destination has no budget; no unapproved funding')
    s['budgets_before']=budget;save()
   if s['members']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items())]},step='add_exact_three')
   if s['bids']:ex.call(s,save,'PATCH','/api/advert/v1/bids',{'bids':[{'advert_id':int(cid),'nm_bids':v}for cid,v in sorted(s['bids'].items())]},step='set_recommendations_325')
   after=ex.configs(s,save,IDS);ex.verify(s,after)
   for cid,nm in PAIRS:
    row=next((v for v in after[str(cid)]['nm_settings']if v['nm_id']==nm),None)
    if row is None or row['bids_kopecks']['recommendations']!=325 or after[str(cid)]['status']!=9 or after[str(cid)]['settings']['placements']['search']:raise Stop('Exact placement/member/bid verification failed')
   s.update(status='verified',after=after,verified_at=stamp(),wb_writes=sum(v['status']=='accepted'for v in s['steps'].values()))
   for k in ('resume_after','waiting_path','safe_error'):s.pop(k,None)
   save()
   for cid in IDS:
    key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   print('Three exact SKU recommendations at325verified; no funding/start/Telegram/model calls');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>=deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':run()
