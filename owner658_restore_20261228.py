"""Exact owner658 restoration after temporary withdrawal; no MS/FBO/Ozon writes."""
import os,json,time,requests
from stock_deploy_support import runtime_db
from stock_execution_fence import cloud_writer,require_article_allowed,EXPLICIT_HOLDS
from stock_operation_store import Store,canonical,digest,Stopped
from stock_shared_requests import SharedRequests
import tg_agent_new as g
ROOT='technical:owner658-restore:2026-12-28';ART='658-fiorebag-brown'
SCOPE={0:(1863255,1662227788,2),2:(2126188,2205272667,20)}
def save(s,d):
 s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),'{}',digest({}),'owner658-restore',d['started']))
def api(cab,method,path,body=None):
 if method=='PUT':
  wh,chrt,target=SCOPE[cab];assert path=='/api/v3/stocks/'+str(wh) and body=={'stocks':[{'chrtId':chrt,'amount':target}]}
 rr=requests.request(method,'https://marketplace-api.wildberries.ru'+path,headers={'Authorization':g.cabinet_tokens()[cab]},json=body,timeout=(10,45),allow_redirects=False)
 assert rr.status_code in (200,204),('WB',rr.status_code)
 return rr.json() if rr.content else None
def current():
 result={}
 for cab,(wh,chrt,target) in SCOPE.items():
  rows=api(cab,'POST','/api/v3/stocks/'+str(wh),{'chrtIds':[chrt]})['stocks']
  assert len(rows)==1 and rows[0].get('chrtId')==chrt and type(rows[0]['amount'])is int
  result[cab]=rows[0]['amount']
 return result
require_article_allowed(ART)
assert all(f'0-noelbag-green{i}' in EXPLICIT_HOLDS for i in range(1,41))
with cloud_writer(runtime_db()):
 with runtime_db() as db:
  s=Store(db,postgres=True);shared=SharedRequests(s,budget=g.check_run_budget)
  g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put
  g.load_cabinet_fbo=lambda *args:None
  g.STOCK_APPROVED_WAREHOUSES=[[1863255],[854652],[2126188]]
  g.cached_wb_warehouse_ids=lambda token:g.STOCK_APPROVED_WAREHOUSES[g.cabinet_tokens().index(token)]
  row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone();db.commit()
  d=json.loads(row[0]) if row else dict(started=time.time(),status='checking',complete=False)
  if d.get('complete'):raise SystemExit('Already complete; no replay')
  with s.transaction():save(s,d)
  actual=current()
  for seq,b,state,_ in s.operations(ROOT):
   if state in ('sent','uncertain'):
    if actual[b['cabinet']]!=b['target']:raise Stopped('Unknown prior result; read only, never resend')
    s.transition(ROOT,seq,state,'confirmed',{'actual':b['target'],'reconciled':True})
  import stock_regular_service as service
  old=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',('technical:stock-daily:2026-12-28:0700',)).fetchone();db.commit()
  assert old
  source=service.capture(g,{ART},json.loads(old[0])['source']['sales'])
  from stock_owner_accessory_capacity import scoped_capacity
  p=scoped_capacity(g,source,{ART:{}})
  native=p.get('owner_native',{}).get('values',{}).get(ART)
  assert native is not None and ART not in p.get('blocked',{})
  free=p['available_moscow'][ART]-native
  other=sum(x.get(ART,0) or 0 for i,x in enumerate(source['fbs']) if i not in SCOPE)
  assert free-other>=22,'Previous22 no longer fit free Moscow stock'
  cards=service.restored_cards(source)
  for cab,(wh,chrt,target) in SCOPE.items():
   selected=[c for c in cards[cab] if g.norm(c.get('vendorCode'))==ART]
   assert len(selected)==1 and [x['chrtID'] for x in selected[0]['sizes']]==[chrt]
   assert ART in g.eligible_articles(cards[cab])
  d.update(capacity=dict(physical=p['physical_moscow'][ART],available=p['available_moscow'][ART],native=native,other=other),capacity_at=min(p['observed_at'],p['physical_observed_at'],p['owner_native']['observed_at']),status='prepared')
  actual=current()
  with s.transaction():
   save(s,d)
   assert not s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(ART,)).fetchone(),'Another plan owns article'
   s.sql('INSERT INTO stock_sku_locks VALUES(?,?)',(ART,ROOT))
   existing={b['cabinet'] for _,b,_,_ in s.operations(ROOT)}
   for cab,(wh,chrt,target) in SCOPE.items():
    assert actual[cab] in (0,target),'Live stock differs from pre-removal backup'
    if cab in existing:continue
    b=dict(article=ART,cabinet=cab,warehouse=wh,chrtId=chrt,before=actual[cab],target=target)
    seq=len(s.operations(ROOT));state='confirmed' if actual[cab]==target else 'prepared'
    s.sql('INSERT INTO stock_operations(run,seq,body,source_state,state) VALUES(?,?,?,?,?)',(ROOT,seq,canonical(b),'prepared',state))
    s.event(ROOT,seq,state,{'owner_command':'верни обратно'})
  for seq,b,state,_ in s.operations(ROOT):
   if state!='prepared':continue
   require_article_allowed(ART)
   assert time.time()-d['capacity_at']<=120,'Fresh reserve proof expired'
   assert current()[b['cabinet']]==b['before'],'Live stock changed'
   with s.transaction():
    assert s.sql("UPDATE stock_operations SET state='sent' WHERE run=? AND seq=? AND state='prepared'",(ROOT,seq)).rowcount==1
    s.event(ROOT,seq,'dispatch_claimed',{'exact_restore':True})
   api(b['cabinet'],'PUT','/api/v3/stocks/'+str(b['warehouse']),{'stocks':[{'chrtId':b['chrtId'],'amount':b['target']}]})
   for delay in (0,5,15,30):
    if delay:time.sleep(delay)
    q=current()[b['cabinet']]
    if q==b['target']:break
   s.transition(ROOT,seq,'sent','confirmed' if q==b['target'] else 'uncertain',{'actual':q,'no_resend':True})
   assert q==b['target'],'Restore not confirmed; never resend'
  final=current();assert final=={0:2,2:20}
  with s.transaction():
   d.update(complete=True,status='complete',final=final,completed_at=time.time());save(s,d)
   s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(ROOT,))
  print(json.dumps(d,ensure_ascii=False))
