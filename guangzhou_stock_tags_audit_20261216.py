"""Owner16Dec readonly Guangzhou quantity/order/tag audit. No business mutations."""
import json,time,types
import tg_agent_new as g
from stock_operation_store import Store,canonical,digest,Stopped
from stock_deploy_support import runtime_db,seal
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
import stock_china_mgt_ledger as ledger
from stock_china_mgt import collect_preview,policy
ROOT='technical:guangzhou-stock-tags-audit:2026-12-16'
SCREEN={'143':23,'368':10,'026':9,'369':5,'69':5,'366':5,'372':4,'31':4,'367':4,'371':3,'354':3,'30':3,'370':2,'338':2,'355':2,'356':2,'357':2,'343':1,'345':1,'164':1,'165':1}
with runtime_db() as lease:
 with cloud_writer(lease):
  with runtime_db() as db:
   store=Store(db,postgres=True)
   d=dict(status='reading',started=time.time(),business_writes=0,telegram_messages=0,screenshot_units=92)
   def save():
    with store.transaction():store.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),'{}',digest({}),'owner-readonly-audit',d['started']))
   save();g.check_run_budget=lambda:None
   shared=SharedRequests(store);g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
   original=g.api
   def readonly(method,url,*args,**kw):
    if method.upper() not in ('GET','POST'):raise Stopped('Read-only audit: mutation forbidden')
    if method.upper()=='POST' and not any(v in url for v in ('/content/v2/get/cards/list','/api/v3/stocks/','/api/v3/orders/status')):raise Stopped('Read-only audit: non-read POST forbidden')
    return original(method,url,*args,**kw)
   g.api=readonly;captured=[]
   old_cards=g.get_real_wb_cards_and_scores
   def cards(*a,**kw):
    values=old_cards(*a,**kw);captured.extend(values);return values
   g.get_real_wb_cards_and_scores=cards
   class NoLedgerWrite:
    def __getattr__(self,k):return getattr(store,k)
    def sql(self,q,args=()):
     if q.lstrip().startswith('INSERT INTO stock_runs') and args and args[0]==ledger.ROOT:
      d['reserve_ledger_update_suppressed']=True
      return types.SimpleNamespace(rowcount=0)
     return store.sql(q,args)
   reconcile=ledger.reconcile
   def dry_reconcile(*a,**kw):
    old=shared.store;shared.store=NoLedgerWrite()
    try:return reconcile(*a,**kw)
    finally:shared.store=old
   ledger.reconcile=dry_reconcile
   try:
    preview=collect_preview(g);p=policy()
    d.update(preview=preview,ms_store_id=p['ms_store_id'],warehouse=p['wb_warehouse_id'],observed_at=time.time());save()
    token=g.cabinet_tokens()[2]
    response=g.api('GET',g.WB_CONTENT+'/content/v2/tags',token,retry_read_network=True)
    taglist=response.get('data')
    if not isinstance(taglist,list):raise Stopped('WB tags directory unknown')
    china_tags=[t for t in taglist if str(t.get('name','')).strip().casefold()=='китай']
    d['china_tags']=china_tags;tagids=[t['id'] for t in china_tags]
    tagged=set()
    if tagids:
     cursor={'limit':100};seen=set()
     while True:
      response=g.api('POST',g.WB_CONTENT+'/content/v2/get/cards/list',token,json={'settings':{'sort':{'ascending':True},'cursor':cursor,'filter':{'withPhoto':-1,'tagIDs':tagids}}},retry_read_network=True)
      page=response.get('cards');cur=response.get('cursor')
      if not isinstance(page,list) or not isinstance(cur,dict):raise Stopped('Tag-filtered catalogue incomplete')
      for c in page:
       if c['nmID'] in tagged:raise Stopped('Duplicate tag-filtered card')
       tagged.add(c['nmID'])
      if len(page)<100:break
      key=(cur.get('updatedAt'),cur.get('nmID'))
      if not all(key) or key in seen:raise Stopped('Tag pagination incomplete')
      seen.add(key);cursor=dict(limit=100,updatedAt=key[0],nmID=key[1]);time.sleep(.65)
    d['tag_membership_complete']=True
    byprefix={}
    for c in captured:
     art=g.norm(c.get('vendorCode'));prefix=art.split('-')[0]
     if prefix in SCREEN:byprefix.setdefault(prefix,[]).append(c)
    wanted={r['article']:r for r in preview['rows']}
    ids=sorted({s.get('chrtID',s.get('chrtId')) for group in byprefix.values() for c in group for s in c.get('sizes',[])})
    warehouses=g.api('GET',g.WB_MARKET+'/api/v3/warehouses',token,retry_read_network=True)
    if not isinstance(warehouses,list):raise Stopped('WB warehouses unknown')
    selected=[w for w in warehouses if w['id'] in (2126188,2308581,2373413,2393088) and not w.get('isDeleting')]
    allstocks={}
    for wh in selected:
     values={}
     for off in range(0,len(ids),1000):
      page=ids[off:off+1000]
      stocks=g.api('POST',g.WB_MARKET+'/api/v3/stocks/'+str(wh['id']),token,json={'chrtIds':page},retry_read_network=True).get('stocks')
      if not isinstance(stocks,list):raise Stopped('WB stock rows unknown')
      for row in stocks:
       if row.get('chrtId') not in page or row['chrtId'] in values or type(row.get('amount')) is not int:raise Stopped('WB size/quantity mismatch')
       values[row['chrtId']]=row['amount']
     allstocks[str(wh['id'])]=values
    native=getattr(g,'MS_STOCK_REPORT_PROOFS',{}).get(p['ms_store_id'],{}).get('native_reserves',{})
    output=[]
    for prefix,screen in SCREEN.items():
     group=byprefix.get(prefix,[])
     if len(group)!=1:
      output.append(dict(prefix=prefix,screenshot=screen,error='card missing/ambiguous',matches=[c.get('vendorCode') for c in group]));continue
     c=group[0];art=g.norm(c['vendorCode']);sizes={s.get('chrtID',s.get('chrtId')) for s in c['sizes']}
     stocks={wh:sum(values[i] for i in sizes) if sizes.issubset(values) else None for wh,values in allstocks.items()}
     row=wanted.get(art)
     output.append(dict(article=c['vendorCode'],nmID=c['nmID'],sizes=sorted(sizes),screenshot=screen,physical=row.get('physical') if row else None,pending=row.get('pending') if row else None,free=row.get('free') if row else None,preview_row=row,native_ms_reserve=native.get(art),wb=stocks,china_tag=c['nmID'] in tagged,tags=c.get('tags')))
    d.update(rows=output,warehouses=[{k:w.get(k) for k in ('id','name','isDeleting','isProcessing')} for w in selected],status='complete',finished_at=time.time());save();seal('guangzhou-stock-tags-audit',d)
    print(json.dumps(dict(status='complete',articles=len(output),business_writes=0,telegram_messages=0)),flush=True)
   except Exception as e:
    d.update(status='stopped',error=str(e),error_type=type(e).__name__,retry_after=getattr(e,'wait',0));save();raise
