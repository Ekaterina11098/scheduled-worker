"""Owner return00304: fresh fixed-delta preview. No marketplace or MS writes."""
import copy,json,math,time
import tg_agent_new as g,stock_deploy_support as support
import stock_regular_service as service
from stock_operation_store import Store,canonical,digest,Stopped
from stock_execution_fence import cloud_writer,require_article_allowed
from stock_shared_requests import SharedRequests
from stock_approved_warehouses import install
from stock_unposted_source import collect
from stock_card_evidence import CardCatalog,catalog_evidence,absent_confirmed,active_total
from stock_ozon_source import collect as ozcollect
ROOT='technical:owner-return00304:2026-12-01:preview'
DOC='technical:owner-return00304:2026-12-01:document'
APPLY='technical:owner-return00304:2026-12-01:apply'
WAREHOUSES=[1863255,854652,2126188]
install(g);g.STOCK_FURCOAT_ENABLED=True;g.RUN_DEADLINE=time.monotonic()+3000
original=g.api
def readonly(method,url,*args,**kw):
 if method not in ('GET','POST') or method=='POST' and 'moysklad' in url:raise Stopped('Owner preview is read only')
 return original(method,url,*args,**kw)
g.api=readonly
with cloud_writer(support.runtime_db()):
 with support.runtime_db() as db:
  s=Store(db,postgres=True)
  existing=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(APPLY,)).fetchone();db.commit()
  if existing:
   print(json.dumps(dict(preview_reused=True,reason='durable_apply_exists')),flush=True);raise SystemExit(0)
  def load(ident):
   row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ident,)).fetchone();db.commit()
   if not row:raise Stopped('Required exact baseline missing: '+ident)
   return json.loads(row[0])
  docproof=load(DOC);counts=docproof['counts'];scope=set(counts)
  assert len(scope)==17 and sum(counts.values())==100
  latest=g.api('GET',g.MS_API+'/entity/move/'+docproof['document']['id'],g.MS_TOKEN,wb=False)
  if latest['updated']!=docproof['document']['updated'] or latest['applicable'] is not True:raise Stopped('Return document changed')
  shared=SharedRequests(s,budget=g.check_run_budget);g.STOCK_SHARED_ORDERS=shared;g.STOCK_REQUEST_GATE=shared
  g.STOCK_CANCELLATION_STORE=s;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
  baseline=load('technical:stock-daily:2026-12-01:0700')['source']
  began=time.time();ms,unresolved=g.load_ms_stocks_dict()
  source=dict(started=began,received_at=time.time(),moscow_raw=ms,inventory_raw=ms,cards=[],catalog_proofs=[],fbs=[],sales=copy.deepcopy(baseline['sales'][:3]),unresolved=unresolved,orders_complete=True,warehouses=[])
  for cab,token in enumerate(g.cabinet_tokens()):
   full=g.get_real_wb_cards_and_scores(token)
   for c in full:c['_no_photo']=not bool(c.get('photos'))
   selected=CardCatalog([c for c in full if g.norm(c.get('vendorCode')) in scope],catalog_evidence(full))
   wh=g.cached_wb_warehouse_ids(token)
   if wh!=[WAREHOUSES[cab]]:raise Stopped('Approved MSK warehouse scope changed')
   ids=g.article_size_ids(selected);allids=sorted({i for values in ids.values() for i in values})
   values=g.get_real_wb_stocks(token,allids,WAREHOUSES[cab]) if allids else {}
   totals={art:sum(values[i] for i in sizes) if sizes.issubset(values) else None for art,sizes in ids.items()}
   source['cards'].append([{k:c[k] for k in service.FIELDS if k in c} for c in selected]);source['catalog_proofs'].append(catalog_evidence(selected))
   source['fbs'].append(totals);source['warehouses'].append(wh)
  if baseline.get('ozon') is not None:
   oz=ozcollect(g,scope,baseline['ozon']['sales']);source['ozon']=oz;source['cards'].append(oz['cards']);source['fbs'].append(oz['stocks']);source['sales'].append(oz['sales']);source['warehouses'].append(baseline['warehouses'][3]);source['catalog_proofs'].append({'complete':True,'observed_at':oz['started'],'with_photo':-1,'owner_scope':True})
  proof=collect(g,source);source['unposted_orders']=proof;source['moscow_raw']=proof['physical_moscow'];source['inventory_raw']=proof['physical_moscow'];source['received_at']=proof['received_at']
  cards=service.restored_cards(source);rows=[];targets={};issues=[]
  for art,returned in sorted(counts.items()):
   require_article_allowed(art)
   if art in proof.get('blocked',{}):raise Stopped('Unresolved reserve: '+art)
   before=[];locations=[]
   for cab in range(3):
    sizes=g.article_size_ids(cards[cab]).get(art,set());q=source['fbs'][cab].get(art)
    if not sizes and cab!=2 and absent_confirmed(cards[cab],art,g.cabinet_tokens()[cab]):
     before.append(None);locations.append(None);continue
    if len(sizes)!=1 or type(q) not in (int,float) or not math.isfinite(q) or int(q)!=q or q<0:raise Stopped('Exact three-cabinet identity/quantity missing: '+art)
    before.append(int(q));locations.append(dict(warehouse=WAREHOUSES[cab],chrtId=next(iter(sizes))))
   if before[1] not in (None,0):raise Stopped('IP FBS must already be zero; owner task cannot write IP')
   if art not in g.eligible_articles(cards[2]):raise Stopped('China card not eligible: '+art)
   p=proof['physical_moscow'].get(art);available=proof['available_moscow'].get(art);pending=proof.get('pending',{}).get(art,0);native=proof.get('native_reserves',{}).get(art)
   if any(type(v) not in (int,float) or not math.isfinite(v) for v in (p,available,pending,native)):raise Stopped('Reserve capacity missing: '+art)
   cap=min(available,max(0,p-pending-native))
   oz=(source.get('ozon') or {}).get('stocks',{}).get(art,0)
   if type(oz) not in (int,float):raise Stopped('Ozon stock unknown: '+art)
   room=max(0,math.floor(cap)-active_total(before)-int(oz));add=min(returned,room);target=before.copy();target[2]+=add
   if active_total(target)+oz>cap:raise Stopped('Existing FBS exceeds fresh capacity: '+art)
   targets[art]=target
   rows.append(dict(article=art,returned=returned,physical=p,pending=pending,native_reserve=native,capacity=cap,ozon_fbs=oz,before=before,target=target,add_china=add,reserved_or_unavailable=returned-add,locations=locations))
  result=dict(complete=True,created=time.time(),business_writes=0,document_proof=docproof,source=source,reserve_proof=proof,targets=targets,rows=rows,quantity_requested=100,quantity_planned=sum(r['add_china'] for r in rows),quantity_withheld=sum(r['reserved_or_unavailable'] for r in rows),source_type='fresh_owner_fixed_delta_no_demand_recalculation')
  with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(result),'{}',digest({}),'owner-preview',time.time()))
  print(json.dumps(dict(complete=True,rows=rows,quantity_planned=result['quantity_planned'],quantity_withheld=result['quantity_withheld'],business_writes=0)),flush=True)
