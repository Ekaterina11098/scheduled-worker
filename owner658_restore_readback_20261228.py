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

with cloud_writer(runtime_db()):
 with runtime_db() as db:
  s=Store(db,postgres=True)
  row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone()
  d=json.loads(row[0]);now=current()
  ops=s.operations(ROOT);assert len(ops)==2 and all(state=='confirmed' for _,_,state,_ in ops)
  d.update(status='restored_and_readback',restoration_confirmed=True,last_observed=now,last_observed_at=time.time())
  if now=={0:2,2:20}:d.update(complete=True,status='complete',final=now,completed_at=time.time())
  with s.transaction():save(s,d);s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(ROOT,))
  print(json.dumps(d,ensure_ascii=False))
