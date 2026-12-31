"""New owner-requested live check of IP Moscow fur stock; strictly no stock writes."""
import json,time
import tg_agent_new as g
from stock_deploy_support import runtime_db
from stock_operation_store import Store,Stopped,canonical,digest
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
ROOT='technical:owner-ip-fur-live-check:2026-12-31'
def fur(a):return any(v in a for v in ('furcoat','furpanama','furmanizhka','furscarf','furbigscarf'))
with runtime_db() as lock:
 with cloud_writer(lock):
  with runtime_db() as db:
   s=Store(db,postgres=True);shared=SharedRequests(s,budget=lambda:None)
   g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
   g.check_run_budget=lambda:None;g.RUN_DEADLINE=time.monotonic()+900
   real=g.api
   def readonly(method,url,*args,**kw):
    if method.upper() not in ('GET','POST') or (method.upper()=='POST' and not any(p in url for p in ('/cards/list','/get/cards/list','/stocks/854652'))):raise Stopped('Read-only audit fence')
    return real(method,url,*args,**kw)
   g.api=readonly;token=g.cabinet_tokens()[1]
   cards=g.get_real_wb_cards_and_scores(token)
   selected=[c for c in cards if fur(g.norm(c.get('vendorCode')))]
   maps=g.article_size_ids(selected);wanted=sorted({i for ids in maps.values() for i in ids})
   rows=real('POST',g.WB_MARKET+'/api/v3/stocks/854652',token,json={'chrtIds':wanted},retry_read_network=True).get('stocks')
   if not isinstance(rows,list):raise Stopped('Live stock coverage missing')
   values={}
   for r in rows:
    i=r.get('chrtId')
    if i not in wanted or i in values:raise Stopped('Unexpected stock size identity')
    values[i]=r.get('amount')
   result=[]
   for a,ids in sorted(maps.items()):
    matching=[c for c in selected if g.norm(c.get('vendorCode'))==a]
    result.append(dict(article=a,card_ids=[c.get('nmID') for c in matching],sizes={str(i):values.get(i) for i in sorted(ids)},quantity=sum(values[i] for i in ids) if all(type(values.get(i))in(int,float) for i in ids) else None))
   warehouses=real('GET',g.WB_MARKET+'/api/v3/warehouses',token)
   data=dict(observed_at=time.time(),cabinet=1,warehouse=854652,rows=result,warehouse_info=[{k:w.get(k) for k in ('id','name','officeId','cargoType','deliveryType','isDeleting','isProcessing')} for w in warehouses if w.get('id')==854652],stock_writes=0,guangzhou_requested=False)
   with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(data),'{}',digest({}),'technical-no-executor',time.time()))
   print(json.dumps(dict(root=ROOT,articles=len(result),positive=sum(type(r['quantity'])in(int,float)and r['quantity']>0 for r in result),stock_writes=0)),flush=True)
