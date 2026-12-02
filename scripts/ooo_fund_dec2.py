"""One exact1200KGS owner-approved transfer; conditional resume; no bid changes."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,stamp,verify_budgets,valid_deposit_receipt
from ooo_wb_config_cache import statuses
ROOT='ooo_agent:funding:2026-12-02:42217557:v1';CID=42217557
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':'):return
  super().allowed(key)
def scope(method,path,body,params):
 if(method,path)==('POST','/api/advert/v2/budget')and body=={'advertIds':[CID]}:return
 if(method,path)==('POST','/adv/v1/budget/deposit')and body in ({'sum':1200,'type':0,'return':True},{'sum':1200,'type':1,'return':True})and params=={'id':CID}:return
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':str(CID)}:return
 if(method,path)==('GET','/adv/v0/start')and params=={'id':CID}:return
 if(method,path)in {('GET','/adv/v1/balance'),('GET','/adv/v1/promotion/count')}:return
 raise Stop('Outside exact funding and conditional start; bid/member writes denied')
def run():
 db=DB();a=db.get(ROOT+':authorization')or{}
 exact={'cabinet':'token_1','currency':'KGS','actions':[],'topups':[{'cid':CID,'amount_kgs':1200}],'other_changes':[]}
 if a.get('status')!='approved'or a.get('manifest')!=exact or a.get('manifest_sha256')!=digest(exact)or a.get('conditional_resume')is not True or a.get('telegram_allowed')is not False:raise Stop('Exact owner authorization missing')
 s=db.get(ROOT+':execution')
 if s and s.get('status')=='verified':print('Already verified; no repeated funding');return
 if s and s.get('status')=='attention':raise Stop('Attention requires read-only reconciliation; no replay')
 if not s:s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':digest(exact),'telegram_calls':0,'model_calls':0};db.once(ROOT+':execution',s)
 def save():db.update(ROOT+':execution',s)
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(method,path,kw.get('json'),kw.get('params'))
  if path in ('/adv/v1/budget/deposit','/adv/v0/start')and(db.get(ROOT+':authorization')!=a or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(a['expires_at'])):raise Stop('Approval expired or changed')
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 def current_status():
  path='/adv/v1/promotion/count';pause='wb-pause:'+hashlib.sha256((ex.token+'advert-api.wildberries.ru'+path).encode()).hexdigest();until=float((db.get(pause)or{}).get('until',0))
  if until>time.time():s.update(waiting_path=path,resume_after=until);save();raise Deferred()
  r=ex.request('GET','https://advert-api.wildberries.ru'+path,headers={'Authorization':ex.token},params=None,json=None,timeout=(10,60),allow_redirects=False)
  raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=60
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):
   until=max(until,time.time()+max(delay,60)+3);db.put(pause,{'until':until,'basis':'provider_header'})
  if r.status_code==429:s.update(waiting_path=path,resume_after=until);save();raise Deferred()
  if r.status_code!=200:raise Stop('Current status read rejected')
  out=statuses(r.json()).get(str(CID))
  if not out or out['status']not in (9,11):raise Stop('Campaign not active/paused; no start')
  s['current_status_observation']={'observed_at':stamp(),**out};save();return out['status']
 while time.time()<deadline:
  try:
   if not s.get('budgets_before'):
    b=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':[CID]});verify_budgets(b,[CID]);s['budgets_before']=b;save()
   old=s['steps'].get('deposit_1200',{})
   if old.get('status')!='accepted':
    if old and old.get('status')not in ('rejected_429',):raise Stop('Uncertain/rejected funding retained; no replay')
    if not s.get('wallet'):
     wallet=ex.call(s,save,'GET','/adv/v1/balance')
     if wallet.get('currency')!='KGS':raise Stop('Wallet currency mismatch')
     source=0 if wallet.get('balance',0)>=1200 else 1 if wallet.get('net',0)>=1200 else None
     if source is None:raise Stop('Insufficient confirmed wallet')
     constraint=db.get('ooo_agent:sol_dialog:v1:funding_constraints')or{}
     if constraint.get('currency')!='KGS'or constraint.get('min_topup_kgs',0)>1200:raise Stop('Cached funding constraint mismatch')
     s.update(wallet=wallet,funding_source=source);save()
    receipt=ex.call(s,save,'POST','/adv/v1/budget/deposit',{'sum':1200,'type':s['funding_source'],'return':True},params={'id':CID},step='deposit_1200')
    if not valid_deposit_receipt(receipt):raise Stop('Accepted funding receipt requires reconciliation; never repeat')
   if not s.get('funding_verified_at'):
    b=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':[CID]});verify_budgets(b,[CID]);receipt=s['steps']['deposit_1200']['response'];before=s['budgets_before']['adverts'][0]['total'];total=b['adverts'][0]['total']
    # An active campaign can spend while the independent read is quota-delayed.
    # Preserve the accepted exact-amount receipt and both actual balances.
    if total<=0 or total>before+1200 or not valid_deposit_receipt(receipt):raise Stop('Accepted funding needs read-only reconciliation; never repeat')
    s.update(funding_after=b,funding_verified_at=stamp(),funding_verification_basis='accepted_exact1200_request_plus_independent_KGS_budget_read; active_spend_can_reduce_balance');save()
   if not s.get('start_checked_at'):
    status=current_status()
    if status==11:ex.call(s,save,'GET','/adv/v0/start',params={'id':CID},step='resume_if_paused')
    s.update(start_checked_at=stamp(),was_paused=status==11);save()
   after=ex.configs(s,save,[CID])[str(CID)]
   before=a['baseline_configuration']
   def immutable(c):return {'currency':c['currency'],'bid_type':c['bid_type'],'settings':c['settings'],'nm_settings':sorted(c['nm_settings'],key=lambda x:x['nm_id'])}
   if after['status']!=9 or immutable(after)!=immutable(before):raise Stop('Final status or unchanged bids/composition verification failed')
   s.update(status='verified',after=after,verified_at=stamp(),wb_writes=sum(v['status']=='accepted'for v in s['steps'].values()))
   for k in ('waiting_path','resume_after','safe_error'):s.pop(k,None)
   save();print('Exact1200KGS funding verified; campaign active; all bids/members unchanged; no Telegram/model calls');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':run()
