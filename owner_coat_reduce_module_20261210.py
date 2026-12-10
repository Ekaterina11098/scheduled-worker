"""Exact owner13 China trash FBS reductions; persistent claims, readback only on ambiguity."""
import json,time,hashlib
from stock_operation_store import Stopped,canonical,digest
from stock_execution_fence import require_cloud_lease
from stock_storage_health import require_ready
CARDS={'5-furcoat-beige':dict(nmID=2215883910,chrtId=3958762163),'6-furcoat-gray':dict(nmID=2216111729,chrtId=3959073491)}
SIZE_IDS=frozenset(v['chrtId'] for v in CARDS.values())
ROOT='technical:owner-coat-reduce:2026-12-10'
WH=2126188
APPROVAL=dict(owner_date='2026-12-10',action='reduceTwoCoatsToThree',cards=CARDS,warehouse=WH,ip_writes=0)
def saved(s):
 r=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone()
 return json.loads(r[0]) if r else None
def save(s,d):
 s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(ROOT,canonical(d),canonical(APPROVAL),digest(APPROVAL),'owner-trash-zero',d['started']))
def read(g):
 reply=g.api('POST',g.WB_MARKET+'/api/v3/stocks/'+str(WH),g.cabinet_tokens()[2],json={'chrtIds':sorted(SIZE_IDS)},retry_read_network=True)
 vals={}
 if not isinstance(reply.get('stocks'),list):raise Stopped('Stock rows missing')
 for row in reply['stocks']:
  i=row.get('chrtId');q=row.get('amount')
  if i not in SIZE_IDS or i in vals or type(q)is not int or q<0:raise Stopped('Unknown stock or size mismatch')
  vals[i]=q
 if set(vals)!=set(SIZE_IDS):raise Stopped('Incomplete stock coverage; unknown is not zero')
 return vals
def trash_proof(g):
 cards={v['nmID']:v for v in g.get_real_wb_cards_and_scores(g.cabinet_tokens()[2])}
 for art,loc in CARDS.items():
  v=cards.get(loc['nmID'])
  if not v or g.norm(v.get('vendorCode'))!=art or [s.get('chrtID',s.get('chrtId')) for s in v['sizes']]!=[loc['chrtId']]:raise Stopped('Exact active card mismatch')
 return dict(complete=True,observed_at=time.time(),token_sha256=hashlib.sha256(g.cabinet_tokens()[2].encode()).hexdigest())
def validate_intent(intent):
 require_cloud_lease();require_ready()
 if intent.get('coat_reduce_root')!=ROOT or intent.get('warehouse')!=WH:raise Stopped('Wrong trash zero scope')
 s=intent['coat_reduce_store'];d=saved(s)
 if not d or d.get('approval')!=APPROVAL or d.get('complete') or d.get('owner_stop'):raise Stopped('Active owner approval missing')
 p=d.get('trash_proof')or{}
 if not p.get('complete') or not 0<=time.time()-p.get('observed_at',0)<=900 or p.get('token_sha256')!=hashlib.sha256(intent['token'].encode()).hexdigest():raise Stopped('Fresh seller-bound trash evidence missing')
 ops={seq:(b,state) for seq,b,state,_ in s.operations(ROOT)};payload=[]
 for seq in intent['coat_reduce_seqs']:
  b,state=ops[seq];art=b['article'];loc=CARDS.get(art)
  if not loc or state!='sent' or (b['target']>3 or b['target']>b['before']) or b['cabinet']!=2 or b['location']!=dict(warehouse=WH,chrtId=loc['chrtId']):raise Stopped('Exact zero operation required')
  if s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(art,)).fetchone()!=(ROOT,):raise Stopped('SKU lock mismatch')
  if not s.sql('SELECT 1 FROM stock_events WHERE id=?',(digest([ROOT,'dispatch',seq]),)).fetchone():raise Stopped('Dispatch claim missing')
  payload.append(dict(chrtId=loc['chrtId'],amount=b['target']))
 if not 1<=len(payload)<=13 or payload!=intent.get('stocks'):raise Stopped('Exact bounded zero payload required')
def execute(g,s):
 require_cloud_lease();require_ready()
 d=saved(s)
 if d and d.get('complete'):return d
 if d is None:d=dict(approval=APPROVAL,started=time.time())
 if d.get('approval')!=APPROVAL or d.get('owner_stop'):raise Stopped('Owner authorization missing')
 d['trash_proof']=trash_proof(g);d['status']='running'
 with s.transaction():save(s,d)
 actual=read(g)
 for seq,b,state,_ in s.operations(ROOT):
  if state in ('sent','uncertain'):
   value=actual[b['location']['chrtId']]
   if value>3:
    s.transition(ROOT,seq,state,'uncertain',dict(actual=value,no_resend=True));raise Stopped('Unknown prior write: readback only, no resend')
   s.transition(ROOT,seq,state,'confirmed',dict(actual=value,reconciled=True))
 if not d.get('prepared'):
  with s.transaction():
   for seq,(art,loc) in enumerate(sorted(CARDS.items())):
    owner=s.sql('SELECT owner_run FROM stock_sku_locks WHERE article=?',(art,)).fetchone()
    if owner and owner[0]!=ROOT:raise Stopped('Another stock operation owns '+art)
    s.sql('INSERT INTO stock_sku_locks VALUES(?,?) ON CONFLICT(article) DO NOTHING',(art,ROOT))
    q=actual[loc['chrtId']];state='prepared' if q>3 else 'confirmed'
    body=dict(article=art,cabinet=2,before=q,target=min(3,q),location=dict(warehouse=WH,chrtId=loc['chrtId']))
    s.sql('INSERT INTO stock_operations VALUES(?,?,?,?,?)',(ROOT,seq,canonical(body),state,state))
    s.event(ROOT,seq,state,dict(reason='owner13trashzero',actual_before=q))
   d.update(prepared=True,before={a:actual[v['chrtId']] for a,v in CARDS.items()},removed_units=sum(actual.values()));save(s,d)
 pending=[(seq,b) for seq,b,state,_ in s.operations(ROOT) if state=='prepared']
 if pending:
  live=read(g);ready=[]
  with s.transaction():
   for seq,b in pending:
    value=live[b['location']['chrtId']]
    if value<=3:
     s.sql("UPDATE stock_operations SET state='confirmed' WHERE run=? AND seq=? AND state='prepared'",(ROOT,seq));s.event(ROOT,seq,'confirmed',dict(actual=value,no_http=True))
    else:
     # Unsent reductions always remain target zero; preserve actual exposure.
     b=dict(b,before=value);s.sql("UPDATE stock_operations SET body=? WHERE run=? AND seq=? AND state='prepared'",(canonical(b),ROOT,seq))
     s.sql('INSERT INTO stock_events VALUES(?,?,?,?,?,?)',(digest([ROOT,'dispatch',seq]),ROOT,seq,'dispatch_claimed',time.time(),'{}'))
     if s.sql("UPDATE stock_operations SET state='sent' WHERE run=? AND seq=? AND state='prepared'",(ROOT,seq)).rowcount!=1:raise Stopped('Concurrent state change')
     ready.append((seq,b))
   save(s,d)
  if ready:
   from stock_cloud_execution import _INTENT
   payload=[dict(chrtId=b['location']['chrtId'],amount=b['target']) for seq,b in ready]
   intent=dict(coat_reduce_root=ROOT,coat_reduce_store=s,coat_reduce_seqs=[seq for seq,b in ready],token=g.cabinet_tokens()[2],warehouse=WH,stocks=payload,used=False)
   marker=_INTENT.set(intent)
   try:
    validate_intent(intent)
    g.api('PUT',g.WB_MARKET+'/api/v3/stocks/'+str(WH),g.cabinet_tokens()[2],json={'stocks':payload})
   except BaseException:
    for seq,b in ready:s.transition(ROOT,seq,'sent','uncertain',dict(no_resend=True,pre_http_rejected=not intent['used']))
    raise
   finally:_INTENT.reset(marker)
   for delay in (0,5,15,30):
    if delay:time.sleep(delay)
    actual=read(g)
    if all(actual[b['location']['chrtId']]<=3 for seq,b in ready):break
   for seq,b in ready:
    value=actual[b['location']['chrtId']];s.transition(ROOT,seq,'sent','confirmed' if value<=3 else 'uncertain',dict(actual=value,no_resend=True))
 final=read(g)
 if any(v>3 for v in final.values()) or any(state!='confirmed' for seq,b,state,_ in s.operations(ROOT)):raise Stopped('Zero readback not confirmed; no blind resend')
 with s.transaction():
  d.update(status='complete',complete=True,completed_at=time.time(),final={a:final[v['chrtId']] for a,v in CARDS.items()},ip_writes=0);save(s,d)
  s.sql('DELETE FROM stock_sku_locks WHERE owner_run=?',(ROOT,))
 return d
