"""Owner exact13 China trash zero. No IP FBS, no messages, no MS writes."""
import os,time,json
import tg_agent_new as g,stock_owner_coat_restore as m
from stock_deploy_support import runtime_db,seal,error
from stock_operation_store import Store
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
from stock_storage_health import verify_runtime_storage
with runtime_db() as lease:
 with cloud_writer(lease):
  with runtime_db() as db:
   s=Store(db,postgres=True)
   if m.saved(s) is None:
    with s.transaction():m.save(s,dict(approval=m.APPROVAL,started=time.time(),status='authorized'))
   shared=SharedRequests(s,budget=lambda:g.check_run_budget());g.check_run_budget=lambda:None
   g.STOCK_REQUEST_GATE=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put;g.STOCK_SHARED_ORDERS=shared
   os.environ['STOCK_STORAGE_PROOF_FILE']=os.path.join(os.environ['RUNNER_TEMP'],'china-trash-zero-health.json')
   os.environ['STOCK_STORAGE_PROOF_SCOPE']=m.ROOT
   def hw(v):
    d=m.saved(s);d['storage_probe']=v
    with s.transaction():m.save(s,d)
   def hr():
    d=m.saved(s);db.commit();return d['storage_probe']
   probe=dict(scope=m.ROOT,nonce=os.urandom(16).hex());verify_runtime_storage(hw,hr,probe);last=[time.monotonic()]
   def budget():
    if time.monotonic()-last[0]>=90:verify_runtime_storage(hw,hr,probe);last[0]=time.monotonic()
   g.check_run_budget=budget
   real_api=g.api
   def read_retry_api(method,url,token,**kwargs):
    readonly=method.upper()=='GET' or (method.upper()=='POST' and '/api/v3/stocks/' in url)
    for n in range(10):
     try:return real_api(method,url,token,**kwargs)
     except g.RateLimited as ex:
      if not readonly or n==9:raise
      time.sleep(max(1,getattr(ex,'wait',30))+2);budget()
   g.api=read_retry_api
   # Restoration uses physical MSK and accepted orders; FBO is a separate pool.
   g.load_cabinet_fbo=lambda token,cards:None
   # Each publication pool is physical-store specific. GZ stocks cannot consume MSK.
   def moscow_warehouses(token):
    return [[1863255],[854652],[2126188]][g.cabinet_tokens().index(token)]
   g.cached_wb_warehouse_ids=moscow_warehouses
   g.STOCK_APPROVED_WAREHOUSES=[[1863255],[854652],[2126188]]
   try:
    for attempt in range(6):
     try:
      d=m.execute(g,s);readback=m.read(g);break
     except g.RateLimited as ex:
      if attempt==5:raise
      time.sleep(max(1,getattr(ex,'wait',30))+2)
      budget()
    d['post_complete_readback']={str(k):v for k,v in readback.items()};d['post_complete_readback_at']=time.time()
    with s.transaction():m.save(s,d)
    seal('china-trash-zero',d)
    print(json.dumps({k:d.get(k) for k in ('status','complete','removed_units','before','final','ip_writes','post_complete_readback')}),flush=True)
   except Exception as ex:
    d=m.saved(s);d.update(status='stopped',error=str(ex),error_type=type(ex).__name__,retry_after=getattr(ex,'wait',0))
    with s.transaction():m.save(s,d)
    seal('china-trash-zero-error',error(ex));raise
