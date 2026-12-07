"""Owner 07Dec: transfer only panamas/scarves/manizhkas; no positive IP writes."""
import os,time,json
import tg_agent_new as g,stock_owner_ip_transfer as m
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
     ip=g.get_real_wb_cards_and_scores(g.cabinet_tokens()[1])
     scope={g.norm(c.get('vendorCode')) for c in ip if m.accessory(g.norm(c.get('vendorCode')))}
     if not scope:raise Stopped('No exact accessory scope found')
     row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',('technical:stock-daily:2026-12-07:0700',)).fetchone();db.commit()
     sales=json.loads(row[0])['source']['sales']
     old=g.load_cabinet_fbo;g.load_cabinet_fbo=lambda *args:None
     try:source=service.capture(g,scope,sales)
     finally:g.load_cabinet_fbo=old
     if not source.get('orders_complete') or not source.get('unposted_orders',{}).get('complete'):raise Stopped('Fresh complete reservations required')
     d=m.saved(s);d.update(source=source,scope=sorted(scope),status='ready')
     with s.transaction():m.save(s,d)
    result=m.execute(g,s)
    final=m.read_sizes(g,1,[i for ids in result['maps'][1].values() for i in ids])
    china=m.read_sizes(g,2,[result['maps'][2][a][0] for a,p in result['china_plan'].items() if p['moved']])
    result['final_ip_readback']=final;result['final_china_readback']=china
    with s.transaction():m.save(s,result)
    seal('ip-accessories-transfer',result)
    print(json.dumps({k:result.get(k) for k in ('status','execution_complete','cleared_ip_units','china_added','unpublished_units','ip_final_units','budget','china_plan','held','final_ip_readback','final_china_readback')}),flush=True)
   except Exception as exc:
    data=m.saved(s);data.update(status='stopped',error=str(exc),error_type=type(exc).__name__,retry_after=getattr(exc,'wait',0))
    with s.transaction():m.save(s,data)
    seal('ip-accessories-error',error(exc));raise
