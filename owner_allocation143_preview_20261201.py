"""Read-only current single-article allocation, including accepted orders and native reserves."""
import copy,json,time,math,os,sys
import tg_agent_new as g,auto_stock as a,stock_deploy_support as support,stock_regular_service as service
from stock_operation_store import Store,canonical,digest,Stopped
from stock_execution_fence import cloud_writer,WriterUnavailable
from stock_shared_requests import SharedRequests
from stock_approved_warehouses import install
from stock_live_capacity import LiveCapacity,CapacityChanged
from stock_unposted_source import collect
from stock_card_evidence import CardCatalog,catalog_evidence,active_total
from stock_ozon_source import collect as ozcollect
from stock_presence import scarcity_floor
ART='143-reginabag-black'
ROOT='technical:owner-143-allocation-preview:2026-12-01:current'
install(g);g.STOCK_FURCOAT_ENABLED=True;g.RUN_DEADLINE=time.monotonic()+3000
original=g.api
def readonly(method,url,*args,**kw):
 if method not in ('GET','POST') or method=='POST' and 'moysklad' in url:raise Stopped('Allocation preview cannot write business data')
 return original(method,url,*args,**kw)
g.api=readonly
def main():
 with cloud_writer(support.runtime_db()):
  with support.runtime_db() as db:
   s=Store(db,postgres=True);shared=SharedRequests(s,budget=g.check_run_budget)
   g.STOCK_SHARED_ORDERS=shared;g.STOCK_REQUEST_GATE=shared;g.STOCK_CANCELLATION_STORE=s;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
   row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',('technical:stock-daily:2026-12-01:0700',)).fetchone();db.commit();base=json.loads(row[0])['source']
   assert base['orders_complete'] is True
   began=time.time()
   source=dict(started=began,received_at=time.time(),cards=[],catalog_proofs=[],fbs=[],sales=copy.deepcopy(base['sales'][:3]),warehouses=[],orders_complete=True,moscow_raw={},inventory_raw={})
   for cab,token in enumerate(g.cabinet_tokens()):
    full=g.get_real_wb_cards_and_scores(token)
    for c in full:c['_no_photo']=not bool(c.get('photos'))
    selected=CardCatalog([c for c in full if g.norm(c.get('vendorCode'))==ART],catalog_evidence(full))
    g.load_cabinet_fbo(token,selected)
    wh=g.cached_wb_warehouse_ids(token);ids=g.article_size_ids(selected);totals={art:0 for art in ids}
    for warehouse in wh:
     values=g.get_real_wb_stocks(token,sorted({i for group in ids.values() for i in group}),warehouse) if ids else {}
     for art,group in ids.items():
      if not group.issubset(values):totals[art]=None
      elif totals[art] is not None:totals[art]+=sum(values[i] for i in group)
    source['cards'].append([{k:c[k] for k in service.FIELDS if k in c} for c in selected]);source['catalog_proofs'].append(catalog_evidence(selected));source['fbs'].append(totals);source['warehouses'].append(wh)
   if base.get('ozon') is not None:
    oz=ozcollect(g,{ART},base['ozon']['sales']);source['ozon']=oz;source['cards'].append(oz['cards']);source['catalog_proofs'].append({'complete':True,'observed_at':oz['started'],'with_photo':-1,'owner_scope':True});source['fbs'].append(oz['stocks']);source['sales'].append(oz['sales']);source['warehouses'].append(base['warehouses'][3])
   try:proof=LiveCapacity(g,lambda:source).proof(force=True,articles={ART})
   except CapacityChanged:
    source['unposted_orders']=collect(g,source)
    proof=LiveCapacity(g,lambda:source).proof(force=True,articles={ART})
   if ART in proof.get('blocked',{}):raise Stopped('Unresolved reserve: '+str(proof['blocked'][ART]))
   physical=proof['physical_moscow'].get(ART);available=proof['available_moscow'].get(ART);pending=proof.get('pending',{}).get(ART,0);native=proof.get('native_reserves',{}).get(ART)
   if any(type(q) not in (int,float) or not math.isfinite(q) for q in (physical,available,pending,native)):raise Stopped('Current capacity unknown')
   free=min(available,max(0,physical-pending-native))
   cards=service.restored_cards(source);n=4 if ART in (source.get('ozon') or {}).get('locations',{}) else 3
   for cab in range(3):
    mapping=g.article_size_ids(cards[cab]);ids=mapping.get(ART,set());qty=0
    for warehouse in source['warehouses'][cab]:
     values=g.get_real_wb_stocks(g.cabinet_tokens()[cab],sorted(ids),warehouse) if ids else {}
     if not ids.issubset(values):raise Stopped('Current FBS unknown')
     qty+=sum(values[i] for i in ids)
    if ids:source['fbs'][cab][ART]=qty
   before=a.before_quantities(ART,cards[:n],source['fbs'][:n])
   target=a.plan_article(ART,int(free),cards[:n],source['fbs'][:n],source['sales'][:n],keep_presence=scarcity_floor(free,sum(ART in g.eligible_articles(c) for c in cards[:n])))
   if target[1] not in (None,0) or active_total(target)>free:raise Stopped('Allocation violates IP zero or capacity')
   result=dict(complete=True,article=ART,observed_at=time.time(),physical_msk=physical,native_reserve=native,pending_unposted=pending,available_msk=free,before=before,proposed=target,daily_peak=[max(source['sales'][i][1].get(ART,{}).values(),default=0) for i in range(n)],fbo=[next((c.get('_fbo_quantity') for c in catalog if g.norm(c.get('vendorCode'))==ART),None) for catalog in cards[:n]],business_writes=0,source=source,reserve_proof=proof)
   with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(result),'{}',digest({}),'owner-preview',time.time()))
   print(json.dumps({k:v for k,v in result.items() if k not in ('source','reserve_proof')},ensure_ascii=False),flush=True)
try:main()
except Exception as exc:
 wait=getattr(exc,'wait',0)
 if isinstance(exc,WriterUnavailable):wait=30
 if wait:
  with open(os.path.join(os.environ['RUNNER_TEMP'],'allocation143-wait.json'),'w') as f:json.dump({'wait':math.ceil(wait)},f)
  print(json.dumps({'status':'waiting','error_type':type(exc).__name__,'wait':math.ceil(wait)}),flush=True);raise SystemExit(75)
 raise
