"""Owner31Dec: migrate only Moscow China to IP; never call Guangzhou stock endpoints."""
import os,time,json
import tg_agent_new as g,stock_owner_msk_china_ip as m
import stock_regular_service as service
from stock_deploy_support import runtime_db,seal,error
from stock_operation_store import Store,Stopped
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
from stock_approved_warehouses import install
from stock_storage_health import verify_runtime_storage
from stock_performance import preflight
with runtime_db() as lock:
 with cloud_writer(lock):
  with runtime_db() as db:
   s=Store(db,postgres=True);d=m.saved(s)
   if d is None:
    d=dict(approval=m.APPROVAL,started=time.time(),status='authorized')
    with s.transaction():m.save(s,d)
   if d.get('execution_complete'):
    print(json.dumps(dict(scope=m.ROOT,status='already_complete',new_writes=0)),flush=True)
    raise SystemExit(0)
   shared=SharedRequests(s,budget=lambda:g.check_run_budget());g.check_run_budget=lambda:None
   g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
   install(g);g.RUN_DEADLINE=time.monotonic()+2400
   from stock_card_lifecycle import Lifecycle
   g.STOCK_CARD_LIFECYCLE=Lifecycle(g,s,shared);g.STOCK_CANCELLATION_STORE=s
   os.environ['STOCK_STORAGE_PROOF_FILE']=os.path.join(os.environ['RUNNER_TEMP'],'ip-accessories-health.json')
   os.environ['STOCK_STORAGE_PROOF_SCOPE']=m.ROOT
   def hw(v):
    data=m.saved(s);data['storage_probe']=v
    with s.transaction():m.save(s,data)
   def hr():
    data=m.saved(s);db.commit();return data['storage_probe']
   probe=dict(scope=m.ROOT,nonce=os.urandom(16).hex());verify_runtime_storage(hw,hr,probe);last=[time.monotonic()]
   def budget():
    if time.monotonic()-last[0]>=90:verify_runtime_storage(hw,hr,probe);last[0]=time.monotonic()
   g.check_run_budget=budget
   try:
    if not d.get('execution_complete'):preflight(g,shared,orders=False)
    if not d.get('source') or (not d.get('zero_prepared') and time.time()-d['source']['started']>1500):
     row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(m.PREVIEW,)).fetchone();db.commit()
     if not row:raise Stopped('Read-only exact Moscow inventory is missing')
     inventory=json.loads(row[0]);scope={r['article'] for r in inventory['rows']}
     if not scope:raise Stopped('No positive China Moscow stock found')
     sales=[({}, {}) for _ in range(4)]
     old=g.load_cabinet_fbo;g.load_cabinet_fbo=lambda *args:None
     try:source=service.capture(g,scope,sales)
     finally:g.load_cabinet_fbo=old
     if not source.get('orders_complete') or not source.get('unposted_orders',{}).get('complete'):raise Stopped('Fresh complete reservations required')
     d=m.saved(s);d.update(source=source,scope=sorted(scope),status='ready')
     with s.transaction():m.save(s,d)
    if not d.get('execution_complete'):
     from stock_cloud_execution import _INTENT
     real_api=g.api
     def moscow_only(method,url,*args,**kwargs):
      import re
      match=re.search(r'/api/v3/stocks/(\d+)',url)
      if match and int(match.group(1)) not in (1863255,854652,2126188):raise Stopped('Owner transfer excludes all Guangzhou warehouses')
      return real_api(method,url,*args,**kwargs)
     g.api=moscow_only
    result=m.execute(g,s)
    final=m.read_sizes(g,2,[i for ids in result['maps'][2].values() for i in ids])
    china=m.read_sizes(g,1,[result['maps'][1][a][0] for a,p in result['china_plan'].items() if p['moved']])
    result['final_china_msk_readback']=final;result['final_ip_msk_readback']=china
    with s.transaction():m.save(s,result)
    result['moved_rows']=[dict(article=a,added_to_ip=p['moved'],before_ip=p['before'],after_ip=p['target']) for a,p in result['china_plan'].items()]
    result['guangzhou_untouched']=True
    result['cleared_china_msk_units']=result['cleared_ip_units'];result['added_ip_msk_units']=result['china_added']
    with s.transaction():m.save(s,result)
    seal('moscow-china-ip-transfer',result)
    print(json.dumps({k:result.get(k) for k in ('status','execution_complete','cleared_china_msk_units','added_ip_msk_units','unpublished_units','guangzhou_untouched')}),flush=True)
   except Exception as exc:
    data=m.saved(s);data.update(status='stopped',error=str(exc),error_type=type(exc).__name__,retry_after=getattr(exc,'wait',0))
    with s.transaction():m.save(s,data)
    seal('ip-accessories-error',error(exc));raise
