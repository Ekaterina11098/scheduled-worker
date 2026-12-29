"""Owner29Dec: zero WB FBS furcoats across all sizes and cabinets."""
import json,time,datetime as dt,requests
from stock_deploy_support import runtime_db
from stock_execution_fence import cloud_writer
from stock_operation_store import Store,canonical,digest,Stopped
from stock_ozon_source import read as ozread
import tg_agent_new as g
ROOT='technical:owner-coats-zero:2026-12-29'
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
with cloud_writer(runtime_db()):
 with runtime_db() as db:
  s=Store(db,postgres=True)
  row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone()
  d=json.loads(row[0]) if row else dict(started=time.time(),cards=[],before={},after={},complete=False)
  if d.get('complete'):raise SystemExit('Already complete, no replay')
  if d.get('owner_stop'):raise Stopped('Owner stop')
  for cab in range(3):
   cursor={'limit':100};cards=[];seen=set()
   for page in range(100):
    data=api(cab,'POST','/content/v2/get/cards/list',{'settings':{'cursor':cursor,'filter':{'withPhoto':-1}}},content=True)
    chunk=data['cards'];assert isinstance(chunk,list)
    for c in chunk:
     assert c['nmID'] not in seen;seen.add(c['nmID'])
     if 'furcoat' in c.get('vendorCode','').casefold():cards.append(c)
    cur=data['cursor']
    if cur['total']<100:break
    cursor={'limit':100,'updatedAt':cur['updatedAt'],'nmID':cur['nmID']}
   else:raise Stopped('Cards pagination incomplete')
   if not cards:
    assert cab!=2,'No China coat identities found'
    d.setdefault('empty_cabinets',[]).append(cab)
    with s.transaction():save(s,d)
    continue
   binding={}
   for c in cards:
    art=c['vendorCode'];assert 'furcoat' in art.casefold()
    for size in c['sizes']:
     ch=size['chrtID'];assert ch not in binding
     binding[ch]={'article':art,'nmID':c['nmID'],'chrtId':ch,'size':size.get('techSize')}
   d['cards']=[x for x in d['cards'] if x['cabinet']!=cab]+[dict(cabinet=cab,**v) for v in binding.values()]
   warehouses=api(cab,'GET','/api/v3/warehouses');assert isinstance(warehouses,list)
   ids=sorted({x['id'] for x in warehouses}|({2126188,2373413,2393088,2308581} if cab==2 else set()))
   for wh in ids:
    key=str(cab)+':'+str(wh);before=stocks(cab,wh,list(binding))
    d['before'].setdefault(key,before)
    with s.transaction():save(s,d)
    for ch,current in before.items():
     old=[(seq,b,state) for seq,b,state,_ in s.operations(ROOT) if b['cabinet']==cab and b['warehouse']==wh and b['chrtId']==ch]
     if old:
      seq,b,state=old[0]
      if state in ('sent','uncertain') and current==0:s.transition(ROOT,seq,state,'confirmed',{'actual':0,'reconciled':True})
      elif state!='confirmed' or current!=0:raise Stopped('Prior dispatch requires read-only reconciliation')
     elif current>0:
      seq=len(s.operations(ROOT));body=dict(cabinet=cab,warehouse=wh,before=current,target=0,**binding[ch])
      with s.transaction():
       s.sql('INSERT INTO stock_operations(run,seq,body,source_state,state) VALUES(?,?,?,?,?)',(ROOT,seq,canonical(body),'prepared','sent'))
       s.event(ROOT,seq,'dispatch_claimed',{'owner':True,'target':0})
      api(cab,'PUT','/api/v3/stocks/'+str(wh),{'stocks':[{'chrtId':ch,'amount':0}]})
      actual=None
      for delay in (0,5,15,30):
       if delay:time.sleep(delay)
       actual=stocks(cab,wh,[ch]).get(ch)
       if actual==0:break
      s.transition(ROOT,seq,'sent','confirmed' if actual==0 else 'uncertain',{'actual':actual,'no_resend':True})
      if actual!=0:raise Stopped('Zero unconfirmed, no resend')
    final=stocks(cab,wh,list(binding));assert all(v==0 for v in final.values())
    d['after'][key]=final
    with s.transaction():save(s,d)
  d['wb_complete']=True
  with s.transaction():save(s,d)
  pids=set()
  for visibility in ('ALL','ARCHIVED'):
   last=''
   for page in range(100):
    obj=ozread(g,'/v3/product/list',{'filter':{'visibility':visibility},'last_id':last,'limit':100})
    result=obj.get('result',obj);items=result['items'];pids.update(x['product_id'] for x in items)
    nxt=result.get('last_id','')
    if not items or not nxt or nxt==last:break
    last=nxt
   else:raise Stopped('Ozon pagination incomplete')
  oz=[];pids=sorted(pids)
  for i in range(0,len(pids),50):
   info=ozread(g,'/v3/product/info/list',{'product_id':pids[i:i+50]})
   items=info['items'];assert len(items)==len(pids[i:i+50])
   for x in items:
    if 'furcoat' in x.get('offer_id','').casefold() or 'шуб' in x.get('name','').casefold():
     oz.append({k:x.get(k) for k in ('id','offer_id','name','stocks','is_archived')})
  d['ozon_matches']=oz;d['ozon_catalog_count']=len(pids)
  d['complete']=True;d['completed_at']=time.time()
  with s.transaction():save(s,d)
  print(json.dumps(d,ensure_ascii=False))
