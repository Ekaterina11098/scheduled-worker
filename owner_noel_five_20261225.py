"""Owner25Dec: once-only exact numbered Noel initialization, China MSK."""
import os,json,time,math,urllib.request
from contextlib import contextmanager
from stock_operation_store import Store,Stopped,canonical,digest
from stock_execution_fence import cloud_writer,require_cloud_lease
from stock_storage_health import verify_runtime_storage,require_ready
from stock_deploy_support import runtime_db
ROOT='technical:owner-noel-five:2026-12-25'
BASE='0-noelbag-green'
WH=2126188
SCOPE=json.loads("{\"0-noelbag-green4\":{\"nmID\":2699387596,\"chrtId\":4756292183},\"0-noelbag-green33\":{\"nmID\":2699387472,\"chrtId\":4756292051},\"0-noelbag-green9\":{\"nmID\":2699387547,\"chrtId\":4756292127},\"0-noelbag-green26\":{\"nmID\":2699386230,\"chrtId\":4756290520},\"0-noelbag-green10\":{\"nmID\":2699387305,\"chrtId\":4756291869},\"0-noelbag-green7\":{\"nmID\":2699387396,\"chrtId\":4756291996},\"0-noelbag-green19\":{\"nmID\":2699386620,\"chrtId\":4756290934},\"0-noelbag-green2\":{\"nmID\":2699387283,\"chrtId\":4756291845},\"0-noelbag-green18\":{\"nmID\":2699387036,\"chrtId\":4756291483},\"0-noelbag-green22\":{\"nmID\":2699387183,\"chrtId\":4756291683},\"0-noelbag-green16\":{\"nmID\":2699386768,\"chrtId\":4756291096},\"0-noelbag-green8\":{\"nmID\":2699386642,\"chrtId\":4756290962},\"0-noelbag-green1\":{\"nmID\":2699386495,\"chrtId\":4756290807},\"0-noelbag-green21\":{\"nmID\":2699386615,\"chrtId\":4756290926},\"0-noelbag-green11\":{\"nmID\":2699386407,\"chrtId\":4756290712},\"0-noelbag-green39\":{\"nmID\":2699387154,\"chrtId\":4756291654},\"0-noelbag-green24\":{\"nmID\":2699386751,\"chrtId\":4756291078},\"0-noelbag-green29\":{\"nmID\":2699387005,\"chrtId\":4756291444},\"0-noelbag-green28\":{\"nmID\":2699386881,\"chrtId\":4756291258},\"0-noelbag-green5\":{\"nmID\":2699386493,\"chrtId\":4756290804},\"0-noelbag-green37\":{\"nmID\":2699386369,\"chrtId\":4756290671},\"0-noelbag-green17\":{\"nmID\":2699386902,\"chrtId\":4756291284},\"0-noelbag-green6\":{\"nmID\":2699386557,\"chrtId\":4756290866},\"0-noelbag-green3\":{\"nmID\":2699386367,\"chrtId\":4756290675},\"0-noelbag-green35\":{\"nmID\":2699386325,\"chrtId\":4756290627},\"0-noelbag-green14\":{\"nmID\":2699386480,\"chrtId\":4756290795},\"0-noelbag-green31\":{\"nmID\":2699386071,\"chrtId\":4756290326},\"0-noelbag-green30\":{\"nmID\":2699385945,\"chrtId\":4756290190},\"0-noelbag-green36\":{\"nmID\":2699386165,\"chrtId\":4756290445},\"0-noelbag-green25\":{\"nmID\":2699386192,\"chrtId\":4756290474},\"0-noelbag-green32\":{\"nmID\":2699386261,\"chrtId\":4756290561},\"0-noelbag-green38\":{\"nmID\":2699386457,\"chrtId\":4756290760},\"0-noelbag-green20\":{\"nmID\":2699386035,\"chrtId\":4756290283},\"0-noelbag-green23\":{\"nmID\":2699385917,\"chrtId\":4756290162},\"0-noelbag-green15\":{\"nmID\":2699385996,\"chrtId\":4756290239},\"0-noelbag-green40\":{\"nmID\":2699385748,\"chrtId\":4756289841},\"0-noelbag-green27\":{\"nmID\":2699386381,\"chrtId\":4756290686},\"0-noelbag-green34\":{\"nmID\":2699386113,\"chrtId\":4756290384},\"0-noelbag-green13\":{\"nmID\":2699385885,\"chrtId\":4756290122},\"0-noelbag-green12\":{\"nmID\":2699385832,\"chrtId\":4756290067}}")
APPROVAL=dict(root=ROOT,scope=SCOPE,target=5,cabinet=2,warehouse=WH,command='по этим позициям выставь остатки по 5шт; Китай, склад МСК',keep_automatic_hold=True)
CACHE='owner_noel_five:20261225:execution'
def remote(method='GET',body=None):
 key=os.environ['SUPABASE_SECRET_KEY']
 url=os.environ['SUPABASE_URL'].rstrip('/')+'/rest/v1/telegram_api_cache'
 url+=('?on_conflict=cache_key' if method=='POST' else '?cache_key=eq.'+CACHE+'&select=payload')
 headers={'apikey':key,**({} if (key).startswith("sb_secret_") else {"Authorization": "Bearer " + (key)}),'Content-Type':'application/json','Prefer':'resolution=merge-duplicates'}
 with urllib.request.urlopen(urllib.request.Request(url,headers=headers,data=None if body is None else json.dumps(body).encode(),method=method),timeout=60) as r:
  return json.load(r) if method=='GET' else None
OUT=dict(root=ROOT)
def publish():
 remote('POST',dict(cache_key=CACHE,payload=OUT,updated_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),expires_at='2027-01-25T00:00:00Z'))
def saved(s):
 row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone()
 return json.loads(row[0]) if row else None
def save(s,d):
 s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),canonical(APPROVAL),digest(APPROVAL),'owner-noel-five',d['started']))
def check_identity(cards):
 matches={}
 for c in cards:
  a=str(c.get('vendorCode') or '').strip().casefold()
  if a not in SCOPE:continue
  if a in matches or c.get('nmID')!=SCOPE[a]['nmID'] or not c.get('photos'):raise Stopped('Exact active photo card identity changed')
  sizes=c.get('sizes') or []
  if len(sizes)!=1 or sizes[0].get('chrtID')!=SCOPE[a]['chrtId']:raise Stopped('Exact size changed')
  matches[a]=SCOPE[a]
 if set(matches)!=set(SCOPE):raise Stopped('All40 cards required')
def read(g):
 ids=[v['chrtId'] for v in SCOPE.values()]
 data=g.api('POST',g.WB_MARKET+'/api/v3/stocks/'+str(WH),g.cabinet_tokens()[2],json={'chrtIds':ids},retry_read_network=True)
 if not isinstance(data.get('stocks'),list):raise Stopped('Stock read unknown')
 values={}
 for row in data['stocks']:
  i=row.get('chrtId');q=row.get('amount')
  if i not in ids or i in values or type(q)is not int or q<0:raise Stopped('Stock response identity or amount invalid')
  values[i]=q
 # Missing is explicitly uninitialized, never a synthetic zero.
 return {i:values.get(i) for i in ids}
def validate(intent):
 require_cloud_lease();require_ready()
 s=intent['noel_store'];d=saved(s)
 if intent.get('noel_root')!=ROOT or not d or d.get('approval')!=json.loads(canonical(APPROVAL)) or d.get('complete') or d.get('owner_stop'):raise Stopped('Exact active owner approval required')
 if not 0<=time.time()-d.get('capacity_at',0)<=120:raise Stopped('Fresh capacity expired')
 ops={i:(b,state) for i,b,state,_ in s.operations(ROOT)}
 expected=[]
 for seq in intent['noel_seqs']:
  b,state=ops[seq];a=b['article']
  if a not in SCOPE or state!='sent' or b['target']!=5 or b['cabinet']!=2 or b['location']!={'warehouse':WH,'chrtId':SCOPE[a]['chrtId']}:raise Stopped('Exact approved operation required')
  if s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(a,)).fetchone()!=(ROOT,):raise Stopped('Missing owner SKU lock')
  if not s.sql('SELECT 1 FROM stock_events WHERE id=?',(digest([ROOT,'dispatch',seq]),)).fetchone():raise Stopped('Committed dispatch required')
  expected.append(dict(chrtId=SCOPE[a]['chrtId'],amount=5))
 if not 1<=len(expected)<=40 or intent['warehouse']!=WH or intent['stocks']!=expected:raise Stopped('Owner bounded payload mismatch')
def execute(g,s):
 require_cloud_lease();require_ready()
 d=saved(s)
 if d and d.get('complete'):return d
 if d and d.get('owner_stop'):raise Stopped('Owner stopped')
 d=d or dict(started=time.time(),approval=json.loads(canonical(APPROVAL)))
 # Reconcile existing sent/uncertain by READ ONLY. Never repeat a claimed write.
 current=read(g)
 for seq,b,state,_ in s.operations(ROOT):
  if state in ('sent','uncertain'):
   actual=current[b['location']['chrtId']]
   if actual!=5:raise Stopped('Prior dispatched quantity unconfirmed; never resend')
   s.transition(ROOT,seq,state,'confirmed',dict(actual=actual,reconciled=True))
 check_identity(g.get_real_wb_cards_and_scores(g.cabinet_tokens()[2]))
 import stock_regular_service as service
 old=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',('technical:stock-daily:2026-12-25:0700',)).fetchone()
 if not old:raise Stopped('Current order reference missing')
 source=service.capture(g,{BASE},json.loads(old[0])['source']['sales'])
 from stock_owner_accessory_capacity import scoped_capacity
 proof=scoped_capacity(g,source,{BASE:{}})
 if BASE in proof.get('blocked',{}) or BASE not in proof.get('available_moscow',{}):raise Stopped('Base physical capacity unresolved')
 native=proof.get('owner_native',{}).get('values',{}).get(BASE)
 if native is None:raise Stopped('Native reserve unknown')
 from stock_current_order_reserve import ledger_key
 ledger=g.STOCK_SHARED_ORDERS.get(ledger_key(g,source))
 if not ledger or ledger.get('order_catalog_complete') is not True:raise Stopped('Current accepted orders missing')
 clone_pending=sum(u['quantity'] for u in ledger.get('order_catalog',[]) if u['article'] in SCOPE)
 other=sum(x.get(BASE,0) or 0 for x in source['fbs'])
 capacity=math.floor(proof['available_moscow'][BASE]-native-other-clone_pending)
 if capacity<200:raise Stopped('200 clone units do not fit free Moscow base pool')
 current=read(g)
 if any(q not in (None,0,5) for q in current.values()):raise Stopped('Unexpected current quantity: owner preview changed')
 d.update(status='prepared',capacity_at=min(proof['observed_at'],proof['physical_observed_at'],proof['owner_native']['observed_at'],time.time()),capacity=dict(base=BASE,physical=proof['physical_moscow'][BASE],available=proof['available_moscow'][BASE],native=native,other_published=other,clone_pending=clone_pending,free_for_clones=capacity),before=current)
 ops=s.operations(ROOT);byart={b['article']:(i,b,state) for i,b,state,_ in ops}
 with s.transaction():
  save(s,d)
  for a,binding in sorted(SCOPE.items()):
   if a in byart:continue
   if s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(a,)).fetchone():raise Stopped('Article already owned')
   s.sql('INSERT INTO stock_sku_locks VALUES(?,?)',(a,ROOT))
   seq=len(s.operations(ROOT));b=dict(article=a,cabinet=2,before=current[binding['chrtId']],target=5,location=dict(warehouse=WH,chrtId=binding['chrtId']))
   state='confirmed' if b['before']==5 else 'prepared'
   s.sql('INSERT INTO stock_operations(run,seq,body,source_state,state) VALUES(?,?,?,?,?)',(ROOT,seq,canonical(b),'prepared',state))
   s.event(ROOT,seq,state,dict(owner_once=True,already_at_target=state=='confirmed'))
 from stock_cloud_execution import _INTENT
 for start in range(0,40,40):
  items=[(i,b) for i,b,state,_ in s.operations(ROOT) if state=='prepared'][:40]
  if not items:break
  live=read(g)
  if any(live[b['location']['chrtId']]!=b['before'] for i,b in items):raise Stopped('Live quantity changed before dispatch')
  if time.time()-d['capacity_at']>110:raise Stopped('Capacity expired before dispatch')
  with s.transaction():
   for i,b in items:
    s.sql("UPDATE stock_operations SET state='sent' WHERE run=? AND seq=? AND state='prepared'",(ROOT,i))
    s.sql('INSERT INTO stock_events VALUES(?,?,?,?,?,?)',(digest([ROOT,'dispatch',i]),ROOT,i,'dispatch_claimed',time.time(),'{}'))
  payload=[dict(chrtId=b['location']['chrtId'],amount=5) for i,b in items]
  intent=dict(noel_root=ROOT,noel_store=s,noel_seqs=[i for i,b in items],token=g.cabinet_tokens()[2],warehouse=WH,stocks=payload,used=False)
  marker=_INTENT.set(intent)
  try:validate(intent);g.api('PUT',g.WB_MARKET+'/api/v3/stocks/'+str(WH),g.cabinet_tokens()[2],json={'stocks':payload})
  finally:_INTENT.reset(marker)
  for delay in (0,5,15,30):
   if delay:time.sleep(delay)
   final=read(g)
   if all(final[b['location']['chrtId']]==5 for i,b in items):break
  for i,b in items:s.transition(ROOT,i,'sent','confirmed' if final[b['location']['chrtId']]==5 else 'uncertain',dict(actual=final[b['location']['chrtId']],no_resend=True))
  if any(state=='uncertain' for i,b,state,_ in s.operations(ROOT)):raise Stopped('Write not confirmed; never resend')
 final=read(g)
 if len(final)!=40 or any(q!=5 for q in final.values()):raise Stopped('All40 final quantities must equal5')
 with s.transaction():
  d.update(complete=True,status='complete',final=final,completed_at=time.time(),confirmed=40,total=200);save(s,d)
  s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(ROOT,))
 return d
def main():
 import tg_agent_new as g
 from stock_shared_requests import SharedRequests
 os.environ['STOCK_STORAGE_PROOF_FILE']=os.path.join(os.environ['RUNNER_TEMP'],'owner-noel-five-proof.json')
 os.environ['STOCK_STORAGE_PROOF_SCOPE']=ROOT
 def hw(v):OUT['storage_probe']=v;publish()
 def hr():return remote()[0]['payload']['storage_probe']
 with runtime_db() as lease:
  with cloud_writer(lease):
   with runtime_db() as db:
    s=Store(db,postgres=True);probe=dict(scope=ROOT,nonce=os.urandom(16).hex());verify_runtime_storage(hw,hr,probe);last=[time.monotonic()]
    def budget():
     if time.monotonic()-last[0]>=60:verify_runtime_storage(hw,hr,probe);last[0]=time.monotonic()
    shared=SharedRequests(s,budget=budget);g.check_run_budget=budget
    g.STOCK_REQUEST_GATE=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put;g.STOCK_SHARED_ORDERS=shared
    # Retain full fresh source and physical/reserve validation; only MSK target is writable.
    g.STOCK_APPROVED_WAREHOUSES=[[1863255],[854652],[2126188]]
    g.load_cabinet_fbo=lambda token,cards:None  # FBO is not part of this FBS-only owner action.
    g.cached_wb_warehouse_ids=lambda token:[[1863255],[854652],[2126188]][g.cabinet_tokens().index(token)]
    import stock_cloud_execution as transport
    original=transport.validate_transport
    def guarded(method,url,token,payload=None):
     if method.upper() in ('PUT','DELETE','PATCH') and '/stocks/' in url:
      intent=transport._INTENT.get()
      if not intent or intent.get('noel_root')!=ROOT:raise Stopped('Exact one-off intent required')
      validate(intent)
     return original(method,url,token,payload)
    transport.validate_transport=guarded
    try:result=execute(g,s);OUT.update(result);publish();print('Confirmed40 cards, five each; total200; China Moscow only.')
    except BaseException as exc:
     OUT.update(status='stopped',error_type=type(exc).__name__,error=str(exc),journal=saved(s));publish();raise
if __name__=='__main__':main()
