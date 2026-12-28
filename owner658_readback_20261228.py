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
  s=Store(db,postgres=True);d=saved(s);assert d and d['wb_complete']
  d['fbo_fresh']={}
  for cab,(nm,chrt) in enumerate(BIND):
   reader=os.getenv('WB_FINANCE_TOKEN_'+str(cab+1)) or g.cabinet_tokens()[cab]
   host='https://seller-analytics-api.wildberries.'+('cn' if cab==2 else 'ru')
   try:
    rr=requests.post(host+'/api/analytics/v1/stocks-report/wb-warehouses',headers={'Authorization':reader},json={'nmIds':[nm],'limit':250000,'offset':0},timeout=(10,50),allow_redirects=False)
    if rr.status_code==200:
     rows=rr.json()['data']['items'];assert isinstance(rows,list) and len(rows)<250000 and all(x['nmId']==nm for x in rows)
     d['fbo_fresh'][str(cab)]={'complete':True,'quantity':sum(x['quantity'] for x in rows),'observed_at':time.time()}
    else:d['fbo_fresh'][str(cab)]={'complete':False,'http':rr.status_code}
   except Exception as ex:d['fbo_fresh'][str(cab)]={'complete':False,'error':str(ex)[:180]}
  try:
   offers=[];last='';seen=set()
   while True:
    v=ozread(g,'/v3/product/list',{'filter':{'visibility':'ALL'},'limit':1000,'last_id':last})
    block=v.get('result',v);items=block['items'];assert isinstance(items,list)
    offers += [x for x in items if '658' in str(x.get('offer_id',''))]
    if len(items)<1000:break
    last=block['last_id'];assert last and last not in seen;seen.add(last)
   d['ozon_prefix_matches']=offers;d['ozon_catalog_complete']=True
  except Exception as ex:d['ozon_catalog_error']=str(ex)
  with s.transaction():save(s,d)
  print(json.dumps({'fbo':d['fbo_fresh'],'ozon':d.get('ozon_prefix_matches'),'ozon_error':d.get('ozon_catalog_error')},ensure_ascii=False))
