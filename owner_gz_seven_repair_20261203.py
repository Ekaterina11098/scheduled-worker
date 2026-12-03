"""Owner-authorized seven-SKU Guangzhou repair, same durable pool executor."""
import os,time,json,math
import tg_agent_new as g,stock_deploy_support as support
from stock_operation_store import Store,canonical,digest,Stopped
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
from stock_storage_health import verify_runtime_storage
import stock_china_mgt_daily as d
ROOT=d.OWNER_RESERVE_REPAIR
g.RUN_DEADLINE=time.monotonic()+2400
os.environ['STOCK_STORAGE_PROOF_FILE']=os.path.join(os.environ['RUNNER_TEMP'],'gz-repair-storage-proof.json')
os.environ['STOCK_STORAGE_PROOF_SCOPE']=ROOT
with cloud_writer(support.runtime_db()):
 with support.runtime_db() as db:
  s=Store(db,postgres=True);shared=SharedRequests(s,budget=g.check_run_budget)
  g.STOCK_SHARED_ORDERS=shared;g.STOCK_REQUEST_GATE=shared;g.STOCK_CANCELLATION_STORE=s;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
  original_budget=g.check_run_budget;last=[0]
  def writeproof(v):
   with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT+':storage',canonical(v),'{}',digest({}),'technical-no-executor',time.time()))
  def readproof():
   row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT+':storage',)).fetchone();db.commit();return json.loads(row[0])
  def budget():
   original_budget()
   if time.monotonic()-last[0]>=60:
    verify_runtime_storage(writeproof,readproof,dict(scope=ROOT,nonce=os.urandom(16).hex()));last[0]=time.monotonic()
  g.check_run_budget=budget;shared.budget=budget;budget()
  original_api=g.api
  def scoped(method,url,token,*args,**kwargs):
   if method not in ('GET','POST'):
    if not (method=='PUT' and url==g.WB_MARKET+'/api/v3/stocks/2373413' and token==g.cabinet_tokens()[2]):raise Stopped('Only exact Guangzhou China stock write authorized')
   if method=='POST' and 'moysklad' in url:raise Stopped('MS business writes prohibited')
   return original_api(method,url,token,*args,**kwargs)
  g.api=scoped
  parent=dict(owner_authorization=d.REPAIR_AUTHORIZATION,created_at=time.time())
  with s.transaction():
   s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING',(ROOT,canonical(parent),'{}',digest({}),'owner-reserve-repair',time.time()))
  result=d.Pool(s,ROOT).publish(g)
  rows=result['preview']['rows'];ids=[r['location']['chrtId'] for r in rows]
  actual=g.get_real_wb_stocks(g.cabinet_tokens()[2],ids,2373413)
  final={r['article']:actual.get(r['location']['chrtId']) for r in rows}
  if any(final[r['article']]!=r['target'] for r in rows):raise Stopped('Final seven SKU readback changed; no blind stock resend')
  parent.update(execution_complete=True,completed_at=time.time(),final_fbs=final,rows=rows,child_scope=result['approval']['scope'],ip_stock_writes=0)
  with s.transaction():s.sql('UPDATE stock_runs SET snapshot=? WHERE id=?',(canonical(parent),ROOT))
  print(json.dumps(dict(complete=True,final_fbs=final,ip_stock_writes=0),ensure_ascii=False),flush=True)
