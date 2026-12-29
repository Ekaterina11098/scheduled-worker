"""Owner29Dec: zero WB FBS furcoats across all sizes and cabinets."""
import json,time,datetime as dt,requests
from stock_deploy_support import runtime_db
from stock_execution_fence import cloud_writer
from stock_operation_store import Store,canonical,digest,Stopped
from stock_ozon_source import read as ozread
import tg_agent_new as g
ROOT='technical:owner-coats-inspect:2026-12-29'
assert dt.datetime.now(dt.timezone.utc)<dt.datetime(2026,12,30,tzinfo=dt.timezone.utc)
def api(cab,method,path,body=None,content=False):
 time.sleep(.7)
 base='https://content-api.wildberries.ru' if content else 'https://marketplace-api.wildberries.ru'
 r=requests.request(method,base+path,headers={'Authorization':g.cabinet_tokens()[cab]},json=body,timeout=(10,50),allow_redirects=False)
 if r.status_code not in (200,204):raise Stopped('WB '+str(cab)+' HTTP '+str(r.status_code))
 return r.json() if r.content else None
def stocks(cab,wh,ids):
 out={}
 for i in range(0,len(ids),100):
  batch=ids[i:i+100];rows=api(cab,'POST','/api/v3/stocks/'+str(wh),{'chrtIds':batch})['stocks']
  assert isinstance(rows,list)
  for x in rows:
   assert x['chrtId'] in batch and type(x['amount'])is int and x['amount']>=0 and x['chrtId'] not in out
   out[x['chrtId']]=x['amount']
 return out
def save(s,d):
 s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),'{}',digest({}),'owner-coats-zero',d['started']))

import os
with runtime_db() as db:
 s=Store(db,postgres=True)
 old=json.loads(s.sql('SELECT snapshot FROM stock_runs WHERE id=?',('technical:owner-coats-zero:2026-12-29',)).fetchone()[0])
 d={'started':time.time(),'fbs':{},'fbo':{},'complete':False}
 for cab in (1,2):
  cards=[c for c in old['cards'] if c['cabinet']==cab and c['article'] in ('2-furcoat-beigemelange','6-furcoat-gray')]
  ids=[c['chrtId'] for c in cards]
  warehouses=api(cab,'GET','/api/v3/warehouses')
  for wh in sorted({w['id'] for w in warehouses}|({2126188,2373413,2393088,2308581} if cab==2 else set())):
   d['fbs'][str(cab)+':'+str(wh)]=stocks(cab,wh,ids)
  reader=os.getenv('WB_FINANCE_TOKEN_'+str(cab+1)) or g.cabinet_tokens()[cab]
  host='https://seller-analytics-api.wildberries.'+('cn' if cab==2 else 'ru')
  r=requests.post(host+'/api/analytics/v1/stocks-report/wb-warehouses',headers={'Authorization':reader},json={'nmIds':[c['nmID'] for c in cards],'limit':250000,'offset':0},timeout=(10,50),allow_redirects=False)
  d['fbo'][str(cab)]={'http':r.status_code}
  if r.status_code==200:d['fbo'][str(cab)]['data']=r.json()
 d['complete']=True;d['observed_at']=time.time()
 with s.transaction():save(s,d)
 print(json.dumps(d,ensure_ascii=False))
