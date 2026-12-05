"""One exact private owner amendment: pause plus exclusions, no funding/resume/TG."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,validate,project,stamp
from ooo_wb_config_cache import statuses,reusable
from ooo_composition_review import observe
TASK='ooo_agent:owner_amend:2026-12-05:v1'
MH='05495820aa3db63748ed4d60ca64dff0d469d8f64fcdab022fbe47803153237f'
BH='f0c168a93a810f5ef1552e042f3651445dd64cc00ea6402143787c09e95006c2'
SH='7c46e70979a189de0f2bdbdcf38e11faabd6b28e64e2e6363271921ec1944284'
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(TASK+':')or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def approve(a,source):
 m=a['manifest'];validate(m)
 if a.get('status')!='approved'or digest(m)!=MH or a.get('manifest_sha256')!=MH or a.get('baseline_sha256')!=BH or a.get('source_manifest_sha256')!=SH or a.get('telegram_allowed')is not False or a.get('funding_allowed')is not False or a.get('resume_allowed')is not False or m.get('topups')!=[]or m.get('other_changes')!=[]:raise Stop('Exact amendment authorization required')
 if source.get('manifest_sha256')!=SH or digest(source.get('manifest',{}))!=SH or source.get('status')!='attention'or source.get('execution',{}).get('steps')!={}or source.get('execution',{}).get('safe_error')!='Would empty campaign':raise Stop('Original preflight stop differs; never replay accepted/uncertain writes')
 cuts=[x for x in m['actions']if x['kind']=='exclude_sku'];pauses=[x for x in m['actions']if x['kind']=='pause_campaign']
 if len(m['actions'])!=4 or len(cuts)!=3 or len(pauses)!=1 or any(x not in source['manifest']['actions']for x in cuts):raise Stop('Amendment scope differs')
 return m
def run():
 db=DB();a=db.get(TASK+':authorization')or{};old=db.get(TASK+':execution')
 if old and old.get('status')=='verified':print('Already verified; no replay');return
 original=db.get(a.get('source_approval_key',''))or{};m=approve(a,original)
 ids=sorted({x['cid']for x in m['actions']});cuts={(x['cid'],x['nm'])for x in m['actions']if x['kind']=='exclude_sku'};pause=next(x['cid']for x in m['actions']if x['kind']=='pause_campaign')
 if old and old.get('status')=='attention':raise Stop('Attention retained; read-only reconciliation required')
 s=old or {'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':MH,'funding_calls':0,'resume_calls':0,'telegram_calls':0,'model_calls':0}
 if not old:db.once(TASK+':execution',s)
 def save():
  s['wb_writes']=sum(x.get('status')=='accepted'for x in s['steps'].values());db.update(TASK+':execution',s)
 def guard():
  if db.get(TASK+':authorization')!=a or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(a['expires_at']):raise Stop('Amendment changed or expired')
  approve(a,db.get(a['source_approval_key'])or{})
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');body=kw.get('json');params=kw.get('params');allowed=False
  if(method,path)==('GET','/adv/v1/promotion/count')and body is None and params is None:allowed=True
  if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':','.join(map(str,ids))}:allowed=True
  if(method,path)==('GET','/adv/v0/pause')and params=={'id':pause}and body is None:allowed=True;guard()
  if(method,path)==('PATCH','/adv/v0/auction/nms')and body=={'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items())]}:
   deleted=[(x['advert_id'],n)for x in body['nms']for n in x['nms']['delete']]
   if len(deleted)==3 and set(deleted)==cuts and all(x['nms']['add']==[]for x in body['nms']):allowed=True;guard()
  if not allowed:raise Stop('Request outside exact pause/three exclusions; no funding/resume/bids')
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 while time.time()<deadline:
  try:
   if not s.get('before'):
    guard();base=db.get(TASK+':baseline')or{};before=base.get('configurations',{})
    path='/adv/v1/promotion/count';key='wb-pause:'+hashlib.sha256((ex.token+'advert-api.wildberries.ru'+path).encode()).hexdigest();until=float((db.get(key)or{}).get('until',0))
    if until>time.time():s.update(resume_after=until,waiting_path=path);save();raise Deferred()
    r=ex.request('GET','https://advert-api.wildberries.ru'+path,headers={'Authorization':ex.token},json=None,params=None,timeout=(10,60),allow_redirects=False)
    raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
    try:delay=float(raw or 0)
    except ValueError:delay=60
    if delay>time.time()-86400:delay=max(0,delay-time.time())
    if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):
     until=max(until,time.time()+max(delay,60)+3);db.put(key,{'until':until,'basis':'provider_header'})
    if r.status_code==429:s.update(resume_after=until,waiting_path=path);save();raise Deferred()
    if r.status_code!=200:raise Stop('Status preflight rejected')
    current=statuses(r.json());s['statuses_observed_at']=stamp();save()
    valid=set(before)==set(map(str,ids))and all(reusable({'status':'verified_read','observed_at':base['observed_at'],'configuration':before[str(cid)]},current.get(str(cid)))for cid in ids)
    if not valid:before=ex.configs(s,save,ids)
    if digest({k:project(v)for k,v in before.items()})!=BH:raise Stop('Approved baseline changed')
    s.update(ex.prepare(m,before),before=before,baseline_observed_at=stamp());save()
   if not s.get('steps')and time.time()-datetime.datetime.fromisoformat(s['baseline_observed_at']).timestamp()>1800:
    fresh=ex.configs(s,save,ids)
    if digest({k:project(v)for k,v in fresh.items()})!=BH:raise Stop('Baseline changed during quota wait')
    s['baseline_observed_at']=stamp();save()
   ex.call(s,save,'GET','/adv/v0/pause',params={'id':pause},step='owner_approved_pause')
   ex.call(s,save,'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items())]},step='three_originally_approved_exclusions')
   after=ex.configs(s,save,ids);ex.verify(s,after)
   if len(after[str(pause)]['nm_settings'])!=2 or after[str(pause)]['status']!=11 or any(len(v['nm_settings'])!=13 for k,v in after.items()if k!=str(pause)):raise Stop('Exact final counts/status differ')
   s.update(status='verified',after=after,verified_at=stamp())
   for k in('resume_after','waiting_path','safe_error'):s.pop(k,None)
   save()
   for cid in ids:
    key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   parent=db.get(a['source_approval_key'])or{}
   if parent.get('manifest_sha256')!=SH or parent.get('execution',{}).get('steps')!={}:raise Stop('Original package changed after amendment')
   parent.update(status='resolved_with_owner_amendment',resolution={'execution_key':TASK+':execution','manifest_sha256':MH,'verified_at':s['verified_at'],'original_last_two_exclusions_replaced_by_explicit_owner_pause':True})
   db.update(a['source_approval_key'],parent)
   print('Explicit pause with both members retained and three exact exclusions verified; zero funding/resume/Telegram');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':run()