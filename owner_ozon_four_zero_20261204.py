"""Exact owner four-offer Ozon zero; no WB or MS business writes."""
import os,time,json,uuid
import tg_agent_new as g,stock_deploy_support as support
from stock_operation_store import Store,canonical,digest,Stopped
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
from stock_storage_health import verify_runtime_storage,require_ready
from stock_ozon_source import collect,integer
from stock_ozon_execution import dispatch_group,readback_group,validate_binding
from stock_group_execution import CachedStore
ROOT='technical:owner-ozon-four-zero:2026-12-04'
ARTS={'177-angelabag-brown':'177-AngelaBag-brown','531-noelbag-grey':'531-NoelBag-cream','38-gretabag-green':'38-GretaBag-green','35-elsabag-brown':'35-ElsaBag-brown'}
APPROVAL=dict(date='2026-12-04',offers=ARTS,target=0,ozon_only=True,ip_stock_writes=0,reason='owner_remove_and_pause_until_explicit_resume')
g.RUN_DEADLINE=time.monotonic()+1200
original=g.api
def readonly(method,url,*args,**kw):
 if method not in ('GET','POST') or method=='POST' and 'moysklad' in url:raise Stopped('No WB or MS business writes')
 return original(method,url,*args,**kw)
g.api=readonly
os.environ['STOCK_STORAGE_PROOF_FILE']=os.path.join(os.environ['RUNNER_TEMP'],'ozon-four-zero-proof.json')
os.environ['STOCK_STORAGE_PROOF_SCOPE']=ROOT
with cloud_writer(support.runtime_db()):
 with support.runtime_db() as db:
  s=Store(db,postgres=True);shared=SharedRequests(s,budget=g.check_run_budget)
  g.STOCK_SHARED_ORDERS=shared;g.STOCK_REQUEST_GATE=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
  original_budget=g.check_run_budget;last=[0]
  def writeproof(v):
   with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT+':storage',canonical(v),'{}',digest({}),'technical-no-executor',time.time()))
  def readproof():
   r=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT+':storage',)).fetchone();db.commit();return json.loads(r[0])
  def budget():
   original_budget()
   if time.monotonic()-last[0]>=60:
    verify_runtime_storage(writeproof,readproof,dict(scope=ROOT,nonce=os.urandom(16).hex()));last[0]=time.monotonic()
  g.check_run_budget=budget;shared.budget=budget;budget()
  saved=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone();db.commit()
  root=json.loads(saved[0]) if saved else None
  if root and root['approval']!=APPROVAL:raise Stopped('Owner approval drift')
  if not root:
   oz=collect(g,set(ARTS),({},{}))
   if set(oz['locations'])!=set(ARTS):raise Stopped('All four approved offers required')
   reader=g.load_ms_stocks_dict
   while hasattr(reader,'_stock_uncached_reader'):reader=reader._stock_uncached_reader
   physical_at=time.time();physical,unresolved=reader()
   runs={a:'cloud:'+str(uuid.uuid5(uuid.NAMESPACE_URL,ROOT+':'+a)) for a in ARTS}
   root=dict(approval=APPROVAL,runs=runs,locations=oz['locations'],before=oz['stocks'],started_at=time.time(),complete=False)
   with s.transaction():
    s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?)',(ROOT,canonical(root),'{}',digest({}),'owner-ozon-zero',time.time()))
    for art,offer in ARTS.items():
     loc=oz['locations'][art];before=integer(oz['stocks'][art]);raw=physical.get(art)
     if loc['offer_id']!=offer or type(raw) not in (int,float):raise Stopped('Exact offer and physical context required')
     op=dict(article=art,cabinet=3,before=before,target=0,location=loc)
     ops=[op] if before else []
     plan=dict(article=art,before=[None,None,None,before],target=[None,None,None,0],operations=ops)
     snap=dict(article=art,observed_at=time.time(),moscow_source_stock=raw,physical_observed_at=physical_at,ozon_location=loc,ozon_scope_digest=oz['scope_digest'],ozon_mapping_digest=oz['mapping_digest'],owner_approval=APPROVAL,scope='ozon_only_reduction',unobserved_wb_cabinets=[0,1,2])
     validate_binding(snap,plan)
     rid=runs[art]
     s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?)',(rid,canonical(snap),canonical(plan),digest(plan),'cloud',time.time()))
     if ops:
      s.sql('INSERT INTO stock_sku_locks VALUES(?,?) ON CONFLICT(article) DO NOTHING',(art,rid))
      if s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(art,)).fetchone()!=(rid,):raise Stopped('Active plan owns article')
      s.sql('INSERT INTO stock_operations VALUES(?,?,?,?,?)',(rid,0,canonical(op),'prepared','prepared'));s.event(rid,0,'prepared',dict(owner=digest(APPROVAL),reduction_only=True))
  def reconcile():
   observed=readback_group(g,list(root['locations'].values()))
   for art,rid in root['runs'].items():
    for seq,op,state,_ in s.operations(rid):
     if state in ('sent','uncertain'):
      actual=observed[op['location']['sku']]
      s.transition(rid,seq,state,'confirmed' if actual==0 else 'uncertain',dict(actual=actual,no_resend=True))
   if any(state in ('sent','uncertain') for rid in root['runs'].values() for _,_,state,_ in s.operations(rid)):raise Stopped('Ozon result uncertain: readback only, no resend')
   return observed
  reconcile()
  pending=[(rid,seq,op) for rid in root['runs'].values() for seq,op,state,_ in s.operations(rid) if state=='prepared']
  if pending:
   if any(op['target']!=0 or op['cabinet']!=3 or op['article'] not in ARTS for _,_,op in pending):raise Stopped('Only four Ozon zero operations authorized')
   budget();require_ready()
   values=readback_group(g,[op['location'] for _,_,op in pending])
   if any(values[op['location']['sku']]!=op['before'] for _,_,op in pending):raise Stopped('Ozon quantity changed before unsent zero plan')
   dispatch_group(CachedStore(s),g,pending)
  values=reconcile()
  final={art:values[loc['sku']] for art,loc in root['locations'].items()}
  if any(value!=0 for value in final.values()):raise Stopped('Four Ozon zeros not confirmed')
  with s.transaction():
   for rid in root['runs'].values():s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(rid,))
   root.update(complete=True,completed_at=time.time(),final=final)
   s.sql('UPDATE stock_runs SET snapshot=? WHERE id=?',(canonical(root),ROOT))
  print(json.dumps(dict(complete=True,before=root['before'],final=final,wb_stock_writes=0),ensure_ascii=False),flush=True)
