"""Exact approved four additions/four exclusions. No funding/start/pause/Telegram."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,validate,project,stamp,verify_budgets
from ooo_composition_review import observe
from ooo_wb_config_cache import statuses,reusable
TASK='ooo_agent:owner_apply:2026-12-03:v1'
APPROVED_MANIFEST_SHA256='6f4d098f7565fac9e82fb8d741325deb53f2dc0d97ea55ce1204242a529819c4'
APPROVED_BASELINE_SHA256='43db50baadf717dbf7602c598b357e03ee23272688e7d0fea9101e4760a4c922'
IDS=[];ADDS=set();CUTS=set();CHANGED=[]
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(TASK+':')or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def approve(a):
 m=a['manifest'];validate(m)
 if a.get('status')!='approved'or a.get('cabinet')!='token_1'or a.get('currency')!='KGS'or a.get('telegram_allowed')is not False or m.get('topups')!=[]or m.get('other_changes')!=[]or a.get('resume_ids')!=[]or digest(m)!=a.get('manifest_sha256')or digest(m)!=APPROVED_MANIFEST_SHA256 or a.get('baseline_sha256')!=APPROVED_BASELINE_SHA256:raise Stop('Exact private owner approval required')
 adds=[x for x in m['actions']if x['kind']=='add_sku'];cuts=[x for x in m['actions']if x['kind']=='exclude_sku']
 if len(m['actions'])!=8 or len(adds)!=4 or len(cuts)!=4 or len(set(a.get('readback_ids',[])))!=5 or not{x['cid']for x in m['actions']}<=set(a['readback_ids'])or any(x['placement']!='recommendations'or x['to_minor']!=325 for x in adds):raise Stop('Package differs from approved eight actions')
 return m
def scope(s,method,path,body,params):
 if(method,path)==('GET','/adv/v1/promotion/count')and body is None and params is None:return
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':','.join(map(str,IDS))}:return
 if(method,path)==('POST','/api/advert/v2/budget')and body=={'advertIds':IDS}:return
 if(method,path)==('PATCH','/adv/v0/auction/nms')and body=={'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items())]}:
  actual_adds=[(x['advert_id'],n)for x in body['nms']for n in x['nms']['add']];actual_cuts=[(x['advert_id'],n)for x in body['nms']for n in x['nms']['delete']]
  if len(actual_adds)==4 and len(actual_cuts)==4 and set(actual_adds)==ADDS and set(actual_cuts)==CUTS:return
 if(method,path)==('PATCH','/api/advert/v1/bids')and body=={'bids':[{'advert_id':int(cid),'nm_bids':v}for cid,v in sorted(s['bids'].items())]}:
  rows=[(x['advert_id'],n)for x in body['bids']for n in x['nm_bids']]
  if len(rows)==4 and {(cid,n['nm_id'])for cid,n in rows}==ADDS and all(n['placement']=='recommendations'and n['bid_kopecks']==325 for cid,n in rows):return
 raise Stop('Endpoint/mutation outside exact additions/exclusions; no funding or status changes')
def check_before(before):
 if set(before)!=set(map(str,IDS)):raise Stop('Five-campaign baseline incomplete')
 search=[c for c in before.values()if c['settings']['placements']=={'search':True,'recommendations':False}]
 if len(search)!=1 or search[0]['status']!=11 or len(search[0]['nm_settings'])!=3:raise Stop('Paused search composition changed')
 if any(c['status']!=9 for c in before.values()if c['id']!=search[0]['id']):raise Stop('Active campaign status changed; no automatic resume')
 if any(before[str(cid)]['settings']['placements']!={'search':False,'recommendations':True}for cid in CHANGED if cid!=search[0]['id']):raise Stop('Recommendations-only placement differs')
 if any(n in {x['nm_id']for x in before[str(cid)]['nm_settings']}for cid,n in ADDS):raise Stop('An addition already exists outside this package; reconcile first')
 if any(n not in{x['nm_id']for x in before[str(cid)]['nm_settings']}for cid,n in CUTS):raise Stop('An exclusion already changed outside this package; reconcile first')
def run():
 global IDS,ADDS,CUTS,CHANGED
 db=DB();auth=db.get(TASK+':authorization')or{};manifest=approve(auth)
 IDS=sorted(auth['readback_ids']);ADDS={(x['cid'],x['nm'])for x in manifest['actions']if x['kind']=='add_sku'};CUTS={(x['cid'],x['nm'])for x in manifest['actions']if x['kind']=='exclude_sku'};CHANGED=sorted({x['cid']for x in manifest['actions']})
 destination=next(iter(ADDS))[0];s=db.get(TASK+':execution')
 if s and s.get('status')=='verified':print('Already verified; no replay');return
 if s and s.get('status')=='attention':raise Stop('Attention retained; read-only reconciliation required')
 if not s:
  s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':digest(manifest),'telegram_calls':0,'model_calls':0,'funding_calls':0,'status_write_calls':0};db.once(TASK+':execution',s)
 def save():
  s['wb_writes']=sum(x.get('status')=='accepted'for x in s['steps'].values());db.update(TASK+':execution',s)
 def guard():
  if db.get(TASK+':authorization')!=auth or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(auth['expires_at']):raise Stop('Approval changed or expired')
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(s,method,path,kw.get('json'),kw.get('params'))
  if method=='PATCH':guard()
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 while time.time()<deadline:
  try:
   if not s.get('before'):
    guard();source=db.get(TASK+':baseline')or{};before=source.get('configurations',{})
    path='/adv/v1/promotion/count';pause='wb-pause:'+hashlib.sha256((ex.token+'advert-api.wildberries.ru'+path).encode()).hexdigest();until=float((db.get(pause)or{}).get('until',0))
    if until>time.time():s.update(resume_after=until,waiting_path=path);save();raise Deferred()
    response=ex.request('GET','https://advert-api.wildberries.ru'+path,headers={'Authorization':ex.token},json=None,params=None,timeout=(10,60),allow_redirects=False)
    raw=response.headers.get('Retry-After')or response.headers.get('X-Ratelimit-Retry')or response.headers.get('X-Ratelimit-Reset')
    try:delay=float(raw or 0)
    except ValueError:delay=0
    if delay>time.time()-86400:delay=max(0,delay-time.time())
    if response.status_code==429 or(response.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):
     until=max(until,time.time()+max(delay,60)+3);db.put(pause,{'until':until,'basis':'provider_header'})
    if response.status_code==429:s.update(resume_after=until,waiting_path=path);save();raise Deferred()
    if response.status_code!=200:raise Stop('Current status read rejected')
    current=statuses(response.json());s['statuses_observed_at']=stamp();s['current_statuses']={str(cid):current.get(str(cid))for cid in IDS};save()
    valid=set(before)==set(map(str,IDS))and all(reusable({'status':'verified_read','observed_at':source['observed_at'],'configuration':before[str(cid)]},current.get(str(cid)))for cid in IDS)
    if not valid:before=ex.configs(s,save,IDS)
    check_before(before)
    if digest({k:project(v)for k,v in before.items()})!=auth['baseline_sha256']:raise Stop('Approved composition/bids/status baseline changed')
    s.update(ex.prepare(manifest,before),before=before,baseline_observed_at=stamp());save()
   if not s.get('budgets_before'):
    value=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':IDS});verify_budgets(value,IDS)
    if next(x['total']for x in value['adverts']if x['advertId']==destination)<=0:raise Stop('Destination has no budget; unapproved funding/resume forbidden')
    s['budgets_before']=value;save()
   if s.get('steps',{}).get('exact_eight_memberships',{}).get('status')!='accepted'and time.time()-datetime.datetime.fromisoformat(s['baseline_observed_at']).timestamp()>1800:
    fresh=ex.configs(s,save,IDS)
    if digest({k:project(v)for k,v in fresh.items()})!=auth['baseline_sha256']:raise Stop('Baseline changed during quota wait')
    s['baseline_observed_at']=stamp();save()
   if s['members']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items())]},step='exact_eight_memberships')
   if s['bids']:ex.call(s,save,'PATCH','/api/advert/v1/bids',{'bids':[{'advert_id':int(cid),'nm_bids':v}for cid,v in sorted(s['bids'].items())]},step='four_recommendations_325')
   after=ex.configs(s,save,IDS);ex.verify(s,after)
   for cid,n in ADDS:
    row=next(x for x in after[str(cid)]['nm_settings']if x['nm_id']==n)
    if row['bids_kopecks']['recommendations']!=325 or after[str(cid)]['settings']['placements']!={'search':False,'recommendations':True}:raise Stop('Added placement/bid verification failed')
   search=[c for c in after.values()if c['settings']['placements']=={'search':True,'recommendations':False}]
   if len(search)!=1 or len(search[0]['nm_settings'])!=1 or search[0]['status']!=11:raise Stop('Original remaining search SKU must stay paused')
   if len(after[str(destination)]['nm_settings'])!=10:raise Stop('Exact final destination membership count differs')
   s.update(status='verified',after=after,verified_at=stamp())
   for key in('resume_after','waiting_path','safe_error'):s.pop(key,None)
   save()
   for cid in CHANGED:
    key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   print('Four additions at325/four exclusions verified; five-campaign readback; zero funding/status/Telegram/model calls');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>=deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':run()