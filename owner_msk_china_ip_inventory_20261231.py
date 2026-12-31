"""Owner31Dec read-only Moscow China-to-IP inventory; Guangzhou is not requested."""
import json,time,os
import tg_agent_new as g
from stock_deploy_support import runtime_db
from stock_operation_store import Store,canonical,digest,Stopped
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
from stock_approved_warehouses import install
ROOT='technical:owner-msk-china-to-ip:2026-12-31:inventory'
with runtime_db() as lock:
 with cloud_writer(lock):
  with runtime_db() as db:
   s=Store(db,postgres=True);shared=SharedRequests(s,budget=lambda:None)
   g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
   g.check_run_budget=lambda:None;g.RUN_DEADLINE=time.monotonic()+1800;install(g)
   real=g.api
   def readonly(method,url,*args,**kw):
    if method.upper() not in ('GET','POST') or (method.upper()=='POST' and not any(p in url for p in ('/cards/list','/get/cards/list','/stocks/'))):raise Stopped('Read-only audit endpoint fence')
    return real(method,url,*args,**kw)
   g.api=readonly
   cards=[g.get_real_wb_cards_and_scores(t) for t in g.cabinet_tokens()]
   maps=[g.article_size_ids(c) for c in cards]
   def read(cab,ids,wh):
    out={}
    for off in range(0,len(ids),1000):
     vals=real('POST',g.WB_MARKET+'/api/v3/stocks/'+str(wh),g.cabinet_tokens()[cab],json={'chrtIds':ids[off:off+1000]},retry_read_network=True).get('stocks')
     if not isinstance(vals,list):raise Stopped('Stock rows missing')
     for v in vals:
      if v['chrtId'] in out:raise Stopped('Duplicate stock identity')
      out[v['chrtId']]=v['amount']
    return out
   china=read(2,sorted({v for ids in maps[2].values() for v in ids}),2126188)
   selected={a:sorted(ids) for a,ids in maps[2].items() if any(china.get(i,0)>0 for i in ids)}
   ip=read(1,sorted({i for a in selected for i in maps[1].get(a,[])}),854652)
   rows=[]
   from stock_execution_fence import EXPLICIT_HOLDS
   for a,ids in sorted(selected.items()):
    rows.append(dict(article=a,china_sizes={str(i):china.get(i) for i in ids},china_units=sum(china.get(i,0) for i in ids),ip_sizes={str(i):ip.get(i) for i in sorted(maps[1].get(a,[]))},owner_hold=a in EXPLICIT_HOLDS))
   data=dict(verified_at=time.time(),rows=rows,china_msk_units=sum(r['china_units'] for r in rows),articles=len(rows),guangzhou_requested=False,stock_writes=0)
   with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(data),'{}',digest({}),'technical-no-executor',time.time()))
   print(json.dumps(dict(root=ROOT,articles=len(rows),units=data['china_msk_units'],missing_ip=sum(not r['ip_sizes'] for r in rows),stock_writes=0)),flush=True)
