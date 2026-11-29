"""Resume only existing undelivered China report jobs29; no price execution."""
import json,traceback,uuid
from datetime import timedelta,timezone
from datetime import datetime
from zoneinfo import ZoneInfo
from china_price_state_transport import install
install()
from china_agent.morning_pair import PairWorker
from china_agent.coverage_worker import CoverageWorker
assert str(datetime.now(ZoneInfo('Europe/Moscow')).date())=='2026-11-29'
for section in ('morning','intraday'):
 w=PairWorker('candidates')if section=='morning'else CoverageWorker('intraday')
 w.manual=True
 try:
  if section=='intraday':
   from china_cloud_cost_control import Cache
   c=Cache();root='china_agent:services_recovery29:v1:price:intraday-manual'
   delivery=c.get('china_agent:price_delivery:v2:2026-11-29:intraday')or{}
   if delivery.get('status')=='sent':
    w.audit['status']='already_delivered'
   else:
    assert not c.get(root+':execution'),'Existing manual recovery; reconcile, never replay'
    existing=w.db('GET','business_agent_jobs',params=dict(id='eq.389',agent_id='eq.china',limit=1))
    assert len(existing)==1 and existing[0]['status']=='failed' and existing[0]['request_text']==w.command and existing[0]['update_id']==w.update_id
    assert existing[0]['answer'] is None and not c.get('china_agent:price_delivery:v2:2026-11-29:intraday:part:0'),'Possible previous delivery, no replay'
    assert c.create(root+':before',existing[0])
    assert c.create(root+':execution',dict(status='claimed',job_id=389,wb_writes=0))
    configs=w.db('GET','business_agent_config',params=dict(agent_id='eq.china',active='eq.true',limit=2))
    assert len(configs)==1 and configs[0]['owner_user_id']==5122667182 and configs[0]['chat_id']==-1004342917488
    w.chat=configs[0]['chat_id'];lease=str(uuid.uuid4());w.job=existing[0]
    claimed=w.db('PATCH','business_agent_jobs',params=dict(id='eq.389',agent_id='eq.china',status='eq.failed',attempts='eq.'+str(existing[0]['attempts'])),body=dict(status='running',attempts=existing[0]['attempts']+1,lease_token=lease,lease_until=(datetime.now(timezone.utc)+timedelta(minutes=20)).isoformat()),prefer='return=representation')
    assert len(claimed)==1;w.job=claimed[0]
    answer,trace=w.prepare()
    from china_codex_reports import review_price
    answer,trace=review_price(w,answer,trace)
    saved=w.patch(dict(answer=answer,tool_trace=trace));assert len(saved)==1;w.job=saved[0]
    from china_price_delivery import deliver
    deliver(w)
    result=c.get('china_agent:price_delivery:v2:2026-11-29:intraday')
    assert result and result['status']=='sent'
    c.put(root+':execution',dict(status='verified',job_id=389,receipt=result,wb_writes=0))
  else:w.run()
 except Exception as exc:
  w.audit.update(status='recovery_error',error_type=type(exc).__name__,private_trace=traceback.format_exc())
 finally:
  import requests
  requests.sessions.Session.request=w.original_http
  w.save('china_agent:services_recovery29:v1:price:'+section,w.audit)
  print(json.dumps({k:w.audit.get(k)for k in ['status','job_id','error_type','sent_parts','wb_writes']}))
