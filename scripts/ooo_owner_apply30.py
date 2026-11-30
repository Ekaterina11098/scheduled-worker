"""One owner-approved OOO package, private receipts, no Telegram/model credentials."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,project,validate,stamp,verify_budgets,valid_deposit_receipt
from ooo_composition_review import observe
TASK='ooo_agent:owner_apply:2026-11-30:v1'
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(TASK+':')or key=='ooo_agent:all_campaign_review:2026-11-30:v1:current'or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def scope(auth,state,method,path,body,params):
 ids=auth['readback_ids'];targets={t['cid']:t['amount_kgs']for t in auth['manifest']['topups']}
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':','.join(map(str,sorted(ids)))}:return
 if(method,path)==('PATCH','/adv/v0/auction/nms')and body=={'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(state['members'].items(),key=lambda x:int(x[0]))]}:return
 if(method,path)==('PATCH','/api/advert/v1/bids')and body=={'bids':[{'advert_id':int(cid),'nm_bids':v}for cid,v in sorted(state['bids'].items(),key=lambda x:int(x[0]))]}:return
 if(method,path)==('POST','/api/advert/v2/budget')and set((body or{}).get('advertIds',[]))<=set(ids)and(body or{}).get('advertIds'):return
 if(method,path)==('POST','/adv/v1/budget/deposit')and(params or{}).get('id')in targets and body.get('sum')==targets[params['id']]and body.get('type')in(0,1)and body.get('return')is True:return
 if(method,path)==('GET','/adv/v0/start')and params in[{'id':cid}for cid in auth['resume_ids']]:return
 if(method,path)in{('GET','/adv/v1/balance'),('GET','/api/advert/v1/config')}:return
 raise Stop('Request outside exact approved package')
def funding_readback_matches(state,value,ids):
 verify_budgets(value,ids)
 for row in value['adverts']:
  cid=row['advertId'];step=state.get('steps',{}).get('deposit_'+str(cid)+'_1200',{})
  prior=state.get('funding_before_by_campaign',{}).get(str(cid),{})
  if step.get('status')!='accepted'or step.get('body',{}).get('sum')!=1200 or step.get('params')!={'id':cid}or prior.get('currency')!='KGS'or row['total']!=prior.get('total',-999999)+1200:return False
 return True
def can_reconcile_funding(state):
 return state.get('safe_error')=='Accepted funding requires reconciliation; never repeat'and state.get('composition_verified_at')and all(state.get('steps',{}).get('deposit_'+str(cid)+'_1200',{}).get('status')=='accepted'for cid in(42217183,42217557))and all(v.get('status')=='accepted'for v in state.get('steps',{}).values())

def available_wallet(wallet,steps):
 reserved={0:0,1:0}
 for v in steps.values():
  if v.get('path')!='/adv/v1/budget/deposit':continue
  if v.get('status')in('submitting','uncertain'):raise Stop('Funding outcome uncertain; no additional transfer')
  if v.get('status')=='accepted':
   source=v['body']['type'];reserved[source]+=v['body']['sum']
 return {0:wallet.get('balance',0)-reserved[0],1:wallet.get('net',0)-reserved[1]}
class ExactExecutor(Executor):
 def fund(self,s,save,t,step):
  old=s.get('steps',{}).get(step)
  if old and old.get('status')=='accepted':return
  amount=t['amount_kgs'];cid=t['cid'];constraint=self.db.get('ooo_agent:sol_dialog:v1:funding_constraints')or{}
  if amount!=1200 or constraint.get('currency')!='KGS'or amount<constraint.get('min_topup_kgs',0):raise Stop('Exact approved funding/minimum differs')
  before=next((v for v in s['budgets_before']['adverts']if v['advertId']==cid),{})
  if before.get('currency')!='KGS'or before.get('total')!=0:raise Stop('Verified pre-funding budget missing')
  snapshot=self.db.get(TASK+':funding_wallet_snapshot')or{}
  at=snapshot.get('observed_at');age=time.time()-datetime.datetime.fromisoformat(at).timestamp()if at else 999999
  if not(0<=age<=1800):
   wallet=self.call(s,save,'GET','/adv/v1/balance')
   snapshot={'status':'verified_read','observed_at':stamp(),'wallet':wallet,'basis':'Fresh WB wallet; accepted transfers conservatively reserved'}
   self.db.put(TASK+':funding_wallet_snapshot',snapshot)
  wallet=snapshot['wallet']
  if wallet.get('currency')!='KGS':raise Stop('Funding wallet currency differs')
  remaining=available_wallet(wallet,s['steps']);source=0 if remaining[0]>=amount else 1 if remaining[1]>=amount else None
  if source is None:raise Stop('Insufficient confirmed wallet after reserved transfers')
  s.setdefault('funding_before_by_campaign',{})[str(cid)]=before
  s['funding_wallet_snapshot']=snapshot;s['funding_available_after_reservations']=remaining;save()
  receipt=self.call(s,save,'POST','/adv/v1/budget/deposit',{'sum':amount,'type':source,'return':True},params={'id':cid},step=step)
  if not valid_deposit_receipt(receipt):raise Stop('Accepted deposit receipt requires reconciliation; never repeat')

def run():
 db=DB();auth=db.get(TASK+':authorization')or{}
 if auth.get('status')!='approved'or auth.get('cabinet')!='token_1'or auth.get('currency')!='KGS'or auth.get('telegram_allowed')is not False:raise Stop('Exact private authorization required')
 manifest=auth['manifest'];validate(manifest)
 if digest(manifest)!=auth['manifest_sha256']or len(manifest['actions'])!=32 or {t['cid']:t['amount_kgs']for t in manifest['topups']}!={42217183:1200,42217557:1200}or set(auth['resume_ids'])!={42217183,42217557}:raise Stop('Package identity mismatch')
 s=db.get(TASK+':execution')
 if s and s.get('status')=='verified':print('Already verified; no repeat');return
 if s and s.get('status')=='attention':
  if not can_reconcile_funding(s):raise Stop('Attention retained; read-only reconciliation required')
  s.update(status='preflight',prior_attention=s.pop('safe_error'),funding_reconciliation_started_at=stamp());db.update(TASK+':execution',s)
 if not s:
  s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'authorization_sha256':digest(auth),'telegram_calls':0,'model_calls':0};db.once(TASK+':execution',s)
 def save():
  s['wb_writes']=sum(v.get('status')=='accepted'for v in s['steps'].values());db.update(TASK+':execution',s)
 def guard():
  if db.get(TASK+':authorization')!=auth or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(auth['expires_at']):raise Stop('Approval changed or expired')
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(auth,s,method,path,kw.get('json'),kw.get('params'))
  if method=='PATCH'or path in('/adv/v0/start','/adv/v1/budget/deposit'):guard()
  return requests.request(method,url,**kw)
 ex=ExactExecutor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 while time.time()<deadline:
  try:
   if not s.get('before'):
    source=db.get(auth['baseline_source'])or{};before=source.get('configurations',{})
    age=time.time()-datetime.datetime.fromisoformat(source['observed_at']).timestamp()
    if age<0:raise Stop('Future baseline timestamp')
    if age>1800:
     before=ex.configs(s,save,set(auth['readback_ids']))
     source={'configurations':before,'observed_at':stamp()}
    if digest({k:project(v)for k,v in before.items()})!=auth['baseline_sha256']:raise Stop('Approved baseline changed')
    if set(before)!=set(map(str,auth['readback_ids']))or any(before[str(cid)]['status']!=11 for cid in auth['resume_ids']):raise Stop('Resume baseline differs')
    prepared=ex.prepare(manifest,before);s.update(prepared,before=before,baseline_observed_at=source['observed_at']);save()
   if not s.get('budgets_before'):
    value=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':auth['resume_ids']});verify_budgets(value,auth['resume_ids'])
    if any(r['total']!=0 for r in value['adverts']):raise Stop('Budget changed since approval; no additional funding submitted')
    s['budgets_before']=value;save()
   if not s.get('wallet_preflight_at'):
    wallet=ex.call(s,save,'GET','/adv/v1/balance')
    if wallet.get('currency')!='KGS' or sum(int(wallet.get(k,0)//1200) for k in ('balance','net'))<2:raise Stop('Insufficient confirmed wallet for both transfers')
    at=stamp();db.put(TASK+':funding_wallet_snapshot',{'status':'verified_read','observed_at':at,'wallet':wallet,'basis':'Preflight before memberships; accepted transfers conservatively reserved'})
    s['wallet_preflight_at']=at;save()
   if s.get('steps',{}).get('exact_memberships',{}).get('status')!='accepted':
    age=time.time()-datetime.datetime.fromisoformat(s['baseline_observed_at']).timestamp()
    if age>1800:
     fresh=ex.configs(s,save,set(auth['readback_ids']))
     if digest({k:project(v)for k,v in fresh.items()})!=auth['baseline_sha256']:raise Stop('Configuration changed while waiting; no membership write')
     s['baseline_observed_at']=stamp();save()
   if s['members']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':int(cid),'nms':v}for cid,v in sorted(s['members'].items(),key=lambda x:int(x[0]))]},step='exact_memberships')
   if s['bids']:ex.call(s,save,'PATCH','/api/advert/v1/bids',{'bids':[{'advert_id':int(cid),'nm_bids':v}for cid,v in sorted(s['bids'].items(),key=lambda x:int(x[0]))]},step='exact_bids')
   if not s.get('composition_verified_at'):
    after=ex.configs(s,save,set(auth['readback_ids']));ex.verify(s,after);s.update(composition_after=after,composition_verified_at=stamp());save()
   if not s.get('budgets_before'):
    value=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':auth['resume_ids']});verify_budgets(value,auth['resume_ids'])
    if any(r['total']!=0 for r in value['adverts']):raise Stop('Budget changed since approval; no additional funding submitted')
    s['budgets_before']=value;save()
   for t in manifest['topups']:ex.fund(s,save,t,'deposit_'+str(t['cid'])+'_1200')
   if not s.get('funding_verified_at'):
    cached=s.get('last_http',{}).get('/api/advert/v2/budget',{});at=cached.get('observed_at')
    last_deposit=max(s['steps']['deposit_'+str(cid)+'_1200']['accepted_at']for cid in auth['resume_ids'])
    reusable=at and cached.get('http_status')==200 and at>=last_deposit and 0<=time.time()-datetime.datetime.fromisoformat(at).timestamp()<=1800
    value=cached['response']if reusable else ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':auth['resume_ids']})
    if not funding_readback_matches(s,value,auth['resume_ids']):raise Stop('Accepted funding requires reconciliation; never repeat')
    anomalies={str(cid):s['steps']['deposit_'+str(cid)+'_1200']['response']for cid in auth['resume_ids']if s['steps']['deposit_'+str(cid)+'_1200']['response'].get('total')!=s['funding_before_by_campaign'][str(cid)]['total']+1200}
    s.update(funding_after=value,funding_verified_at=stamp(),funding_readback_observed_at=at if reusable else s['last_http']['/api/advert/v2/budget']['observed_at'],funding_receipt_anomalies=anomalies);save()
   for cid in auth['resume_ids']:
    ex.call(s,save,'GET','/adv/v0/start',params={'id':cid},step='resume_'+str(cid))
   expected=copy.deepcopy(s['expected'])
   for cid in auth['resume_ids']:expected[str(cid)]['status']=9
   check=dict(s,expected=expected);after=ex.configs(s,save,set(auth['readback_ids']));ex.verify(check,after)
   s.update(expected=expected,after=after,status='verified',verified_at=stamp());s.pop('resume_after',None);s.pop('waiting_path',None);save()
   for cid in auth['changed_ids']:
    key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   print('Exact approved exclusions, bids, two 1200-KGS deposits and resumes verified; no Telegram/model calls');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>=deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':run()


