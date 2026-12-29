"""Owner29Dec handwritten exact furcoat quantities, China MSK only."""
import json,time,datetime as dt,requests,math
from stock_deploy_support import runtime_db
from stock_execution_fence import cloud_writer,require_article_allowed,EXPLICIT_HOLDS
from stock_operation_store import Store,canonical,digest,Stopped
from stock_shared_requests import SharedRequests
import tg_agent_new as g
ROOT='technical:owner-coats-publish:2026-12-29';WH=2126188
SCOPE={'6-furcoat-gray':(3959073491,3),'3-furcoat-chocolate':(3958982622,15),'2-furcoat-beigemelange':(3959330750,2),'7-furcoat-black':(3959164313,3)}
assert dt.datetime.now(dt.timezone.utc)<dt.datetime(2026,12,30,tzinfo=dt.timezone.utc)
from stock_cabinet_policy import blocked,validate_plan
assert not blocked('6-furcoat-gray',2) and blocked('6-furcoat-gray',1)
validate_plan({'article':'6-furcoat-gray','before':[0,0,3]}, {'before':[0,0,3],'target':[0,0,3]})
try:validate_plan({'article':'6-furcoat-gray','before':[0,0,3]}, {'before':[0,0,3],'target':[0,0,4]});raise AssertionError('Increase allowed')
except Stopped:pass
assert all(f'0-noelbag-green{i}' in EXPLICIT_HOLDS for i in range(1,41))
print('Policy verification passed: gray preserve, no automatic increase, IP zero, Noel holds')
def save(s,d):
 s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),'{}',digest({}),'owner-coats-publish',d['started']))
def api(method,body):
 if method=='PUT':
  assert all(x['chrtId'] in [v[0] for v in SCOPE.values()] and 0<=x['amount']<=next(v[1] for v in SCOPE.values() if v[0]==x['chrtId']) for x in body['stocks'])
 r=requests.request(method,'https://marketplace-api.wildberries.ru/api/v3/stocks/'+str(WH),headers={'Authorization':g.cabinet_tokens()[2]},json=body,timeout=(10,45),allow_redirects=False)
 assert r.status_code in (200,204),('WB',r.status_code)
 return r.json() if r.content else None
def current():
 rows=api('POST',{'chrtIds':[v[0] for v in SCOPE.values()]})['stocks'];result={v['chrtId']:v['amount'] for v in rows}
 assert set(result)=={v[0] for v in SCOPE.values()} and all(type(v)is int and v>=0 for v in result.values())
 return result
with cloud_writer(runtime_db()):
 with runtime_db() as db:
  s=Store(db,postgres=True);shared=SharedRequests(s,budget=g.check_run_budget)
  g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
  g.load_cabinet_fbo=lambda *args:None
  g.STOCK_APPROVED_WAREHOUSES=[[1863255],[854652],[2126188]]
  g.cached_wb_warehouse_ids=lambda token:g.STOCK_APPROVED_WAREHOUSES[g.cabinet_tokens().index(token)]
  row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone();db.commit()
  d=json.loads(row[0]) if row else dict(started=time.time(),complete=False,status='checking',requested={a:v[1] for a,v in SCOPE.items()})
  if d.get('complete'):raise SystemExit('Already complete, no replay')
  if d.get('owner_stop'):raise Stopped('Owner stop')
  with s.transaction():save(s,d)
  live=current()
  for seq,b,state,_ in s.operations(ROOT):
   if state in ('sent','uncertain'):
    if live[b['chrtId']]!=b['target']:raise Stopped('Unknown dispatch; no resend')
    s.transition(ROOT,seq,state,'confirmed',{'actual':b['target'],'reconciled':True})
  if s.operations(ROOT) and all(x[2]=='confirmed' for x in s.operations(ROOT)):
   with s.transaction():
    d.update(complete=True,status='complete',final=live);save(s,d);s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(ROOT,))
   raise SystemExit('Previously dispatched quantities confirmed, no replay')
  import stock_regular_service as service
  old=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',('technical:stock-daily:2026-12-29:0700',)).fetchone();db.commit();assert old
  # Owner-only scoped reconciliation; shared complete ledger stays unchanged.
  class OwnerShared:
   def __init__(self):self.memory={}
   def get(self,key,*args,**kwargs):
    if not key.startswith('stock-current-order-reserve-v'):return shared.get(key,*args,**kwargs)
    if key not in self.memory:
     baseline=shared.get(key,*args,**kwargs);assert baseline and baseline.get('order_catalog_complete') is True
     local=dict(baseline)
     local['open_units']=[u for u in baseline.get('open_units',[]) if u['article'] in SCOPE]
     local['order_catalog']=[u for u in baseline['order_catalog'] if u['article'] in SCOPE]
     self.memory[key]=local
    return self.memory[key]
   def put(self,key,value,ttl):
    if key.startswith('stock-current-order-reserve-v'):self.memory[key]=value;return
    return shared.put(key,value,ttl)
  owner_shared=OwnerShared();g.STOCK_SHARED_ORDERS=owner_shared
  g.STOCK_FURCOAT_ENABLED=True
  import stock_unposted_source as pending
  real_wb=pending.wb_units;real_oz=pending.ozon_units
  def owner_wb(*args,**kwargs):return [u for u in real_wb(*args,**kwargs) if u['article'] in SCOPE]
  def owner_oz(*args,**kwargs):return [u for u in real_oz(*args,**kwargs) if u['article'] in SCOPE]
  pending.wb_units=owner_wb;pending.ozon_units=owner_oz
  source=service.capture(g,set(SCOPE),json.loads(old[0])['source']['sales'])
  from stock_owner_accessory_capacity import scoped_capacity
  p=scoped_capacity(g,source,{a:{} for a in SCOPE})
  from stock_owner_ip_transfer import catalog_maps,locked_stock
  maps=catalog_maps(g,source);locked,locked_at=locked_stock(g,dict(maps=maps,source=source),set(SCOPE))
  details={};live=current();targets={}
  for art,(ident,wanted) in SCOPE.items():
   require_article_allowed(art)
   assert maps[2].get(art)==[ident],'China size binding changed'
   native=p.get('owner_native',{}).get('values',{}).get(art)
   assert native is not None and art not in p.get('blocked',{}) and locked[art] is not None,'Unresolved free capacity '+art
   free=max(0,math.floor(p['available_moscow'][art]-native-locked[art]))
   targets[art]=min(wanted,free)
   details[art]=dict(requested=wanted,physical=p['physical_moscow'][art],available_after_orders=p['available_moscow'][art],native=native,other_published=locked[art],free=free,target=targets[art],before=live[ident])
   assert live[ident] in (0,targets[art]),'Stock changed before owner publication'
  d.update(details=details,capacity_at=min(p['observed_at'],p['physical_observed_at'],p['owner_native']['observed_at'],locked_at),status='prepared')
  with s.transaction():
   save(s,d)
   for art,(ident,wanted) in SCOPE.items():
    owner=s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(art,)).fetchone()
    assert owner in (None,(ROOT,)),'Article already owned'
    if owner is None:s.sql('INSERT INTO stock_sku_locks VALUES(?,?)',(art,ROOT))
    if any(b['article']==art for _,b,_,_ in s.operations(ROOT)):continue
    seq=len(s.operations(ROOT));target=targets[art]
    body=dict(article=art,cabinet=2,warehouse=WH,chrtId=ident,before=live[ident],target=target)
    s.sql('INSERT INTO stock_operations(run,seq,body,source_state,state) VALUES(?,?,?,?,?)',(ROOT,seq,canonical(body),'prepared','confirmed' if live[ident]==target else 'prepared'))
  ops=[(seq,b) for seq,b,state,_ in s.operations(ROOT) if state=='prepared']
  if ops:
   assert time.time()-d['capacity_at']<=120,'Capacity expired'
   now=current();assert all(now[b['chrtId']]==b['before'] for _,b in ops)
   with s.transaction():
    for seq,b in ops:
     assert s.sql("UPDATE stock_operations SET state='sent' WHERE run=? AND seq=? AND state='prepared'",(ROOT,seq)).rowcount==1
     s.event(ROOT,seq,'dispatch_claimed',{'owner_note':True})
   api('PUT',{'stocks':[{'chrtId':b['chrtId'],'amount':b['target']} for _,b in ops]})
   for delay in (0,5,15,30):
    if delay:time.sleep(delay)
    live=current()
    if all(live[b['chrtId']]==b['target'] for _,b in ops):break
   for seq,b in ops:s.transition(ROOT,seq,'sent','confirmed' if live[b['chrtId']]==b['target'] else 'uncertain',{'actual':live[b['chrtId']],'no_resend':True})
   assert all(x[2]=='confirmed' for x in s.operations(ROOT)),'Not confirmed, no resend'
  with s.transaction():
   d.update(complete=True,status='complete' if targets==d['requested'] else 'partial_capacity',final={a:live[v[0]] for a,v in SCOPE.items()},completed_at=time.time());save(s,d)
   s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(ROOT,))
  print(json.dumps(d,ensure_ascii=False))
