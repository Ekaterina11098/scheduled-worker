"""Owner28Dec temporary658 withdrawal, exact WB identities, no MS writes."""
import os,json,time,requests
from stock_deploy_support import runtime_db
from stock_execution_fence import cloud_writer,require_article_allowed
from stock_operation_store import Store,canonical,digest,Stopped
from stock_ozon_source import read as ozread
import tg_agent_new as g
ROOT='technical:owner658-zero:2026-12-28';ART='658-fiorebag-brown'
BIND=[(1124182918,1662227788),(809061070,1210381133),(1473246055,2205272667)]
def api(cab,method,path,body=None):
 token=g.cabinet_tokens()[cab]
 if method=='PUT':
  assert path.startswith('/api/v3/stocks/') and body=={'stocks':[{'chrtId':BIND[cab][1],'amount':0}]}
 rr=requests.request(method,'https://marketplace-api.wildberries.ru'+path,headers={'Authorization':token},json=body,timeout=(10,50),allow_redirects=False)
 if rr.status_code not in (200,204):raise Stopped('WB '+str(cab)+' HTTP '+str(rr.status_code))
 return rr.json() if rr.content else None
def amount(cab,wh):
 d=api(cab,'POST','/api/v3/stocks/'+str(wh),{'chrtIds':[BIND[cab][1]]})
 rows=d.get('stocks');assert isinstance(rows,list)
 assert all(x.get('chrtId')==BIND[cab][1] and type(x.get('amount'))is int and x['amount']>=0 for x in rows) and len(rows)<=1
 return rows[0]['amount'] if rows else None
def saved(s):
 r=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone()
 return json.loads(r[0]) if r else None
def save(s,d):
 s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),'{}',digest({}),'owner658-withdraw',d['started']))
with cloud_writer(runtime_db()):
 with runtime_db() as db:
  s=Store(db,postgres=True);d=saved(s) or dict(started=time.time(),article=ART,before={},after={},wb_complete=False,complete=False)
  if d.get('complete'):raise SystemExit('Already completed, no replay')
  try:require_article_allowed(ART);raise AssertionError('658 owner hold missing')
  except Stopped:pass
  import stock_regular_service as service
  assert ART in service.EXPLICIT_HOLDS
  for cab,(nm,chrt) in enumerate(BIND):
   # Fresh exact card identity, including sizes, before any write.
   rr=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':g.cabinet_tokens()[cab]},json={'settings':{'cursor':{'limit':100},'filter':{'textSearch':str(nm),'withPhoto':-1}}},timeout=(10,50),allow_redirects=False)
   assert rr.status_code==200
   found=[x for x in rr.json()['cards'] if x.get('nmID')==nm]
   assert len(found)==1 and found[0]['vendorCode'].casefold()==ART and [v['chrtID'] for v in found[0]['sizes']]==[chrt]
   warehouses=api(cab,'GET','/api/v3/warehouses');assert isinstance(warehouses,list)
   ids=sorted({x['id'] for x in warehouses})
   if cab==2:ids=sorted(set(ids)|{2126188,2373413,2393088,2308581})
   for wh in ids:
    key=str(cab)+':'+str(wh);before=amount(cab,wh)
    d['before'].setdefault(key,before)
    with s.transaction():save(s,d)
    old=[(seq,b,state) for seq,b,state,_ in s.operations(ROOT) if b['cabinet']==cab and b['warehouse']==wh]
    if old:
     seq,b,state=old[0]
     if state in ('sent','uncertain'):
      if before!=0:raise Stopped('Prior sent result not zero; read only')
      s.transition(ROOT,seq,state,'confirmed',{'actual':0,'reconciled':True})
     elif state=='confirmed':
      if before not in (None,0):raise Stopped('Confirmed stock changed; no replay')
    elif before is not None and before>0:
     seq=len(s.operations(ROOT));body=dict(cabinet=cab,warehouse=wh,chrtId=chrt,article=ART,before=before,target=0)
     with s.transaction():
      s.sql('INSERT INTO stock_operations(run,seq,body,source_state,state) VALUES(?,?,?,?,?)',(ROOT,seq,canonical(body),'prepared','sent'))
      s.event(ROOT,seq,'dispatch_claimed',{'owner':True,'target':0})
     api(cab,'PUT','/api/v3/stocks/'+str(wh),{'stocks':[{'chrtId':chrt,'amount':0}]})
     actual=None
     for delay in (0,5,15,30):
      if delay:time.sleep(delay)
      actual=amount(cab,wh)
      if actual==0:break
     s.transition(ROOT,seq,'sent','confirmed' if actual==0 else 'uncertain',{'actual':actual,'no_resend':True})
     if actual!=0:raise Stopped('WB zero not confirmed; never resend')
    final=amount(cab,wh);assert final in (None,0)
    d['after'][key]=final
    with s.transaction():save(s,d)
  d['wb_complete']=True
  with s.transaction():save(s,d)
  try:
   oz=ozread(g,'/v3/product/info/list',{'offer_id':['658-FioreBag-brown']})
   items=oz.get('items');assert isinstance(items,list)
   d['ozon']=[{k:x.get(k) for k in ('id','offer_id','sku','is_archived','stocks','statuses')} for x in items]
   assert all(x.get('offer_id','').casefold()==ART for x in items)
   if not items:d['ozon_status']='exact_offer_not_found'
   else:
    assert len(items)==1
    stocks=items[0].get('stocks',{}).get('stocks');assert isinstance(stocks,list)
    if any(x.get('present',0)>0 for x in stocks):raise Stopped('Ozon positive inventory requires exact approved gateway dispatch')
    d['ozon_status']='zero'
   d['complete']=True;d['completed_at']=time.time()
  except Exception as ex:d['ozon_error']=str(ex)
  with s.transaction():save(s,d)
  print(json.dumps(d,ensure_ascii=False))
