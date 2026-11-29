"""Resume only existing undelivered China report jobs29; no price execution."""
import json,traceback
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
  w.run()
 except Exception as exc:
  w.audit.update(status='recovery_error',error_type=type(exc).__name__,private_trace=traceback.format_exc())
 finally:
  import requests
  requests.sessions.Session.request=w.original_http
  w.save('china_agent:services_recovery29:v1:price:'+section,w.audit)
  print(json.dumps({k:w.audit.get(k)for k in ['status','job_id','error_type','sent_parts','wb_writes']}))
