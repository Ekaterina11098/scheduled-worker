"""China trash inventory audit. Business writes and notifications prohibited."""
import os,time,json,hashlib
from datetime import datetime,timezone,timedelta
import tg_agent_new as g
from stock_deploy_support import runtime_db,seal
from stock_operation_store import Store,canonical,digest
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
ROOT='technical:china-trash-audit:2026-12-07'
with runtime_db() as lease:
 with cloud_writer(lease):
  with runtime_db() as db:
   s=Store(db,postgres=True)
   d=dict(status='reading',started=time.time(),business_writes=0,telegram_calls=0)
   def save():
    with s.transaction():s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),'{}',digest({}),'owner-readonly-audit',d['started']))
   save()
   shared=SharedRequests(s,budget=lambda:g.check_run_budget());g.check_run_budget=lambda:None
   g.STOCK_REQUEST_GATE=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put;g.STOCK_SHARED_ORDERS=shared
   original=g.api
   def readonly(method,url,*args,**kwargs):
    if method.upper() not in ('GET','POST'):raise RuntimeError('Read-only audit')
    if method.upper()=='POST' and not any(v in url for v in ('/content/v2/get/cards/','/api/v3/stocks/','/warehouse_remains','/stocks-report/')):raise RuntimeError('Unapproved POST '+url)
    return original(method,url,*args,**kwargs)
   g.api=readonly
   token=g.cabinet_tokens()[2];d['seller_token_digest']=hashlib.sha256(token.encode()).hexdigest()
   try:
    cards=[];cursor={'limit':100};seen=set()
    while True:
     r=g.api('POST','https://content-api.wildberries.ru/content/v2/get/cards/trash',token,json={'settings':{'sort':{'ascending':True},'cursor':cursor}},retry_read_network=True)
     page=r.get('cards');assert isinstance(page,list)
     for c in page:
      assert c['nmID'] not in seen;seen.add(c['nmID']);cards.append(c)
     cur=r.get('cursor')or{};assert type(cur.get('total'))is int
     if cur['total']<100:break
     nxt={k:cur[k] for k in ('trashedAt','nmID')};assert nxt!=cursor;cursor=dict(nxt,limit=100)
    d['trash_count']=len(cards);d['trash_complete']=True
    d['cards']=[{k:c.get(k) for k in ('nmID','vendorCode','sizes','trashedAt','createdAt')} for c in cards];save()
    active=g.get_real_wb_cards_and_scores(token);d['active_count']=len(active)
    ids=sorted({z.get('chrtID',z.get('chrtId')) for c in cards for z in c.get('sizes',[])})
    assert all(type(v)is int for v in ids)
    warehouses=g.api('GET',g.WB_MARKET+'/api/v3/warehouses',token,retry_read_network=True)
    assert isinstance(warehouses,list);d['warehouses']=[{k:w.get(k) for k in ('id','name','isDeleting')} for w in warehouses];save()
    values={}
    for w in warehouses:
     wh=w['id'];vals={}
     for off in range(0,len(ids),1000):
      r=g.api('POST',g.WB_MARKET+'/api/v3/stocks/'+str(wh),token,json={'chrtIds':ids[off:off+1000]},retry_read_network=True)
      assert isinstance(r.get('stocks'),list)
      for z in r['stocks']:
       assert z['chrtId'] in ids and z['chrtId'] not in vals and type(z.get('amount'))is int and z['amount']>=0
       vals[z['chrtId']]=z['amount']
     values[str(wh)]={str(i):vals.get(i) for i in ids}
    d['stocks']=values
    active_ids={c['nmID'] for c in active};active_sizes={z.get('chrtID',z.get('chrtId')) for c in active for z in c.get('sizes',[])}
    d['rows']=[]
    for c in cards:
     sizes=[z.get('chrtID',z.get('chrtId')) for z in c.get('sizes',[])]
     stocks={wh:{str(i):v[str(i)] for i in sizes} for wh,v in values.items()}
     d['rows'].append(dict(nmID=c['nmID'],article=c['vendorCode'],trashedAt=c.get('trashedAt'),sizes=sizes,stocks=stocks,active_nm_overlap=c['nmID'] in active_ids,active_size_overlap=bool(set(sizes)&active_sizes),active_same_article=[x['nmID'] for x in active if g.norm(x.get('vendorCode'))==g.norm(c['vendorCode'])]))
    save()
    if cards:
     try:
      g.load_cabinet_fbo(token,cards)
      fbo={c['nmID']:dict(quantity=c.get('_fbo_quantity'),observed_at=c.get('_fbo_observed_at')) for c in cards}
      d['fbo']=fbo
     except Exception as ex:d['fbo_error']=str(ex)
     save()
     now=datetime.now(timezone.utc);start=now-timedelta(days=28);d['movement_window']={'from':start.isoformat(),'to':now.isoformat()}
     for kind in ('orders','sales'):
      events=[];datefrom=start.isoformat();loops=0
      while True:
       loops+=1;assert loops<=20
       r=g.api('GET','https://statistics-api.wildberries.ru/api/v1/supplier/'+kind,token,params={'dateFrom':datefrom,'flag':0},retry_read_network=True)
       assert isinstance(r,list)
       for x in r:
        if x.get('nmId') in seen:events.append({k:x.get(k) for k in ('nmId','date','lastChangeDate','isCancel','cancelDate','saleID','quantity')})
       if len(r)<80000:break
       nxt=r[-1]['lastChangeDate'];assert nxt!=datefrom;datefrom=nxt
      d[kind]=events;d[kind+'_complete']=True;save()
    d.update(status='complete',completed_at=time.time());save();seal('china-trash-audit',d)
    print(json.dumps(dict(status=d['status'],trash_count=len(cards),rows=d['rows'],fbo=d.get('fbo'),fbo_error=d.get('fbo_error'),orders=d.get('orders'),sales=d.get('sales'),business_writes=0)),flush=True)
   except Exception as ex:
    d.update(status='stopped',error=str(ex),error_type=type(ex).__name__,retry_after=getattr(ex,'wait',0));save();raise
