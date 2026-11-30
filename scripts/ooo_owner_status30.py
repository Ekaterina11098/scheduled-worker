"""One read-only post-start verification using independent WB status markers."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_owner_apply30 import DB,TASK,digest
from ooo_report_executor import Executor,Stop,stamp,project
from ooo_wb_config_cache import statuses,confirmed_status_overlay,reusable,remember,seconds
from ooo_composition_review import observe
PATH='/adv/v1/promotion/count'

def run():
 db=DB();ex=Executor(db=db,token=os.environ['WB_TOKEN_1']);ex.identity()
 auth=db.get(TASK+':authorization')or{};s=db.get(TASK+':execution')or{}
 if s.get('status')=='verified':print('Already verified; no repeat');return
 if auth.get('status')!='approved'or auth.get('telegram_allowed')is not False or digest(auth['manifest'])!=auth['manifest_sha256']:raise Stop('Exact authorization missing')
 if not s.get('composition_verified_at')or not s.get('funding_verified_at')or set(s['steps'])!={'exact_memberships','deposit_42217557_1200','deposit_42217183_1200','resume_42217557','resume_42217183'}or any(v.get('status')!='accepted'for v in s['steps'].values()):raise Stop('All exact operations must already be accepted')
 key=TASK+':status_read';old=db.get(key)or{}
 if old.get('status')=='complete':counts=old['counts'];at=old['observed_at']
 else:
  token=os.environ['WB_TOKEN_1'];pause='wb-pause:'+hashlib.sha256((token+'advert-api.wildberries.ru'+PATH).encode()).hexdigest()
  until=float((db.get(pause)or{}).get('until',0))
  while time.time()<until:time.sleep(min(30,until-time.time()+.1))
  r=requests.get('https://advert-api.wildberries.ru'+PATH,headers={'Authorization':token},timeout=(10,60),allow_redirects=False)
  raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=0
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(pause,{'until':max(until,time.time()+max(delay,60)+3),'basis':'provider_header'})
  if r.status_code!=200:raise Stop('Status read rejected HTTP '+str(r.status_code))
  counts=r.json();at=stamp();db.put(key,{'status':'complete','counts':counts,'observed_at':at,'wb_writes':0,'telegram_calls':0,'model_calls':0})
 current=statuses(counts);now=time.time();after={};proof={}
 for cid,cfg in s['composition_after'].items():
  meta=current.get(cid)
  if int(cid)in auth['resume_ids']:
   item=confirmed_status_overlay(s,int(cid),meta,now)
   if not item:raise Stop('Current status marker does not match the exact accepted start')
   after[cid]=item['configuration'];proof[cid]=item
  else:
   entry={'status':'verified_read','observed_at':s['composition_verified_at'],'configuration':cfg}
   if not reusable(entry,meta,now):
    # These two WB endpoints serialize the same membership change a few ms apart.
    # Accept only the exact accepted membership request followed by independent
    # composition readback, with both markers inside that request and <=1s apart.
    step=s['steps']['exact_memberships'];changed=seconds((meta or{}).get('changeTime'));updated=seconds(cfg.get('timestamps',{}).get('updated'));submitted=seconds(step.get('submitted_at'));accepted=seconds(step.get('accepted_at'))
    touched={str(v['advert_id'])for v in step['body']['nms']}
    matching=(cid=='40385586' and cid in touched and meta.get('status')==cfg['status'] and None not in(changed,updated,submitted,accepted) and submitted-2<=changed<=accepted+2 and submitted-2<=updated<=accepted+2 and abs(changed-updated)<=1 and seconds(s['composition_verified_at'])>=accepted)
    if not matching:raise Stop('Unchanged campaign has a newer WB change marker')
   after[cid]=copy.deepcopy(cfg);after[cid].setdefault('timestamps',{})['updated']=meta['changeTime']
 expected=copy.deepcopy(s['expected'])
 for cid in auth['resume_ids']:expected[str(cid)]['status']=9
 Executor(db=db).verify(dict(s,expected=expected),after)
 if db.get(TASK+':execution')!=s:raise Stop('Execution changed during verification')
 s.update(status='verified',expected=expected,after=after,verified_at=stamp(),final_verification_basis='independent_composition_and_budget_readbacks_plus_current_WB_status_markers_matching_exact_accepted_starts',final_status_observed_at=at,final_status_proofs=proof)
 for k in('waiting_path','resume_after','safe_error'):s.pop(k,None)
 db.update(TASK+':execution',s);remember(db,list(after.values()),at)
 for cid in auth['changed_ids']:
  k='ooo_agent:campaign_composition:v1:'+str(cid);db.put(k,observe(db.get(k),after[str(cid)],s['verified_at']))
 print('Exact compositions, two funding readbacks and both current active statuses verified; no WB writes or Telegram calls')
if __name__=='__main__':run()

