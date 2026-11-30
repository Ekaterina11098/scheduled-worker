"""Resume only five unsubmitted approved funding items after all32 ad actions verify."""
import json,copy,os
from datetime import datetime,timezone
from china_loss_execute import IO
from china_loss_control import PLAN,APPROVAL,digest
from china_daily_ad_actions import process_and_deliver
from china_execution_notice import proven
ROOT='china_agent:owner_r4_funding_recovery:2026-11-30:v1'
AD='daily-2026-11-30-owner-r4-drr-0-buttons-937b22dec12b448192e5e14f-5122667182'
BP='daily-2026-11-30-owner-r4-budgets-0-buttons-36a3989ba54e22d9abc31d79-5122667182'
IDS={'topup:40933588','topup:41298169','topup:41332083','topup:41779660','topup:42068228'}
def run():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker'and os.environ['GITHUB_REF']=='refs/heads/main'
 io=IO();ap=io.get(PLAN+AD);ad=io.get('china_agent:daily_ad_execution:v2:'+AD)
 assert len(ap['items'])==32 and ad['status']=='done'and ad['plan_sha256']==ap['plan_sha256']==digest(ap['items'])
 states={s['id']:s for s in ad['items']}
 assert len(states)==32 and all(proven(i,states[i['id']])for i in ap['items']),'Advertising not fully verified; do not fund early'
 p=io.get(PLAN+BP);a=io.get(APPROVAL+'391');key='china_agent:daily_ad_execution:v2:'+BP;e=io.get(key)
 assert p['plan_sha256']==a['plan_sha256']==digest(p['items'])=='c43da4a20c764cb39b03a50741d47925b3c845299a0af301de48f366ca134e16'
 io.validate_owner(a)
 old=io.get(ROOT)
 if old is None:
  assert e['status']=='done'
  byid={s['id']:s for s in e['items']};items={i['id']:i for i in p['items']}
  blocked=[s for s in e['items']if s['id']in IDS]
  assert len(blocked)==5 and all(s['status']=='blocked'and s.get('reason')=='Сначала подтвердите и дождитесь проверки изменений рекламного отчёта по РК '+str(items[s['id']]['campaign_id'])and not any(k in s for k in ['request','response','submitted_at','bid_phase','wb_writes'])for s in blocked)
  done=[s for s in e['items']if s['id']not in IDS]
  assert len(done)==2 and all(proven(items[s['id']],s)for s in done)
  assert sum(items[s['id']]['amount_cny']for s in done)==300
  assert io.create(ROOT,dict(status='preflight_only_resume',original_states=blocked,execution_key=key,plan_sha256=p['plan_sha256'],recorded_at=datetime.now(timezone.utc).isoformat(),preserved_verified_ids=[s['id']for s in done],maximum_additional_cny=1000))
  e['items']=done;e['status']='running';io.put(key,e)
 else:
  assert old['plan_sha256']==p['plan_sha256']and old['execution_key']==key
 result=process_and_deliver(io,a,p)
 states={s['id']:s for s in result['items']};verified=[i for i in p['items']if proven(i,states.get(i['id'],{}))]
 missing=[dict(id=i['id'],status=states.get(i['id'],{}).get('status'),reason=states.get(i['id'],{}).get('reason'))for i in p['items']if not proven(i,states.get(i['id'],{}))]
 audit=io.get(ROOT);audit.update(status='verified'if not missing else'partial',verified_count=len(verified),verified_funding_cny=sum(i['amount_cny']for i in verified),missing=missing,completed_at=datetime.now(timezone.utc).isoformat());io.put(ROOT,audit)
 print(json.dumps({k:audit[k]for k in ['status','verified_count','verified_funding_cny','missing']},ensure_ascii=False))
if __name__=='__main__':run()
