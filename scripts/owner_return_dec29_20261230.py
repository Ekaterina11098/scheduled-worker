"""One-time owner-authorized return batch, WB China Moscow only, 29 Dec 2026."""
import os,time,json,math,uuid,collections
from datetime import datetime,timezone,timedelta
from threading import RLock
from stock_operation_store import Store,Stopped,canonical,digest
from stock_execution_fence import cloud_writer,require_cloud_lease,EXPLICIT_HOLDS
from stock_deploy_support import runtime_db,seal,error
from stock_return_credit import shared_claims,read_ledger,document,remaining,effective_timestamp,SHARED_PREFIX
from stock_unposted_source import href
from stock_live_capacity import LiveCapacity,fresh
from stock_card_evidence import has_card,absent_confirmed,active_total
from stock_group_execution import CachedStore,group_intent,mark,delayed_readback
from stock_cabinet_policy import blocked as policy_blocked,is_furcoat
from stock_regular_service import capture,restored_cards
from stock_batch_transport import locations_for_article
from stock_storage_health import verify_runtime_storage
from stock_shared_requests import SharedRequests
from stock_card_lifecycle import Lifecycle
from stock_approved_warehouses import install
from stock_ozon_source import collect as ozcollect
from stock_belt_common_pool import ARTICLE as COMMON_BELT

ROOT='technical:stock-owner-return:2026-12-29:v1'
PREF=ROOT+':preflight'
MORNING='technical:stock-daily:2026-12-30:0700'
MGT=MORNING+':china-mgt:warehouse:2373413'
MSK='/api/remap/1.2/entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a'
HK='/api/remap/1.2/entity/store/c599b096-a784-11f1-0a80-15f1000f8193'
WH=2126188
DOCS={
'd4f4aed9-034d-11f2-0a80-03970006d2a3':('00327',13),
'8b985d1d-0358-11f2-0a80-00e700093659':('00328',19),
'de5556e3-0375-11f2-0a80-10a600126356':('00329',31),
'e18ee1c7-037f-11f2-0a80-1e630016a3e7':('00330',28),
'881bc75e-0386-11f2-0a80-0397001849d7':('00332',25),
'1faad819-038b-11f2-0a80-10a600189b0c':('00333',19)}
MANUAL={'016-melaniebag-brown':1,'024-silviabag-gray':1,'1-furpanama-grey':4,'2-furpanama-black':6,'23-furbigscarf-white':1,'238-kendrabag-ginger':3,'253-sadiebag-ginger':1,'39-furmanizhka-black':4,'51-noelbag-green':2,'523-angelabag-black':1}
def must(ok,message):
    if not ok:raise Stopped(message)
def integer(x):
    must(type(x) in (int,float) and math.isfinite(x) and x>=0 and int(x)==x,'Unknown or invalid stock quantity')
    return int(x)
def root(s,key):
    row=s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(key,)).fetchone()
    return json.loads(row[0]) if row else None
def save(s,key,data):
    with s.transaction():
        s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot',(key,canonical(data),'{}',digest({}),'technical-no-executor',time.time()))
def approved_docs(g):
    result={}
    for ident,(name,total) in DOCS.items():
        raw=g.api('GET',g.MS_API+'/entity/move/'+ident,g.MS_TOKEN,wb=False,retry_read_network=True)
        must(raw.get('id')==ident and raw.get('name')==name and raw.get('applicable') is True and not raw.get('deleted') and href(raw.get('sourceStore'))==HK and href(raw.get('targetStore'))==MSK and raw.get('moment','')[:10]=='2026-12-29','Return document identity, posting or date changed: '+name)
        d=document(g,raw,{HK:'Гонконг WB FBO'},MSK)
        must(d and sum(d['quantities'].values())==total,'Return document position count changed: '+name)
        result[ident]=d
    return result
def live_stocks(g,source,rows):
    scope={r['article'] for r in rows};out={}
    for i,token in enumerate(g.cabinet_tokens()):
        wanted={r['locations'][i]['chrtId']:r['article'] for r in rows if r['locations'][i] is not None}
        must(len(wanted)==sum(r['locations'][i] is not None for r in rows),'Duplicate WB size')
        if not wanted:continue
        values=g.get_real_wb_stocks(token,sorted(wanted),source['warehouses'][i][0])
        must(set(values)==set(wanted),'WB FBS readback coverage missing')
        out.update({(a,i):integer(values[k]) for k,a in wanted.items()})
    oz=ozcollect(g,scope,source['sales'][3])
    expected={a for a in scope if a in source['ozon']['locations']}
    must(set(oz['locations'])==expected,'Ozon scoped membership changed')
    for a in expected:
        must(oz['locations'][a]==source['ozon']['locations'][a],'Ozon stock location changed')
        out[(a,3)]=integer(oz['stocks'][a])
    return out
def cap(proof,a):
    must(a not in proof.get('blocked',{}) and a in proof['available_moscow'] and a in proof['physical_moscow'],'MSK/order reservation unknown')
    raw=integer(proof['physical_moscow'][a]);pending=integer(proof.get('pending',{}).get(a,0));free=integer(proof['available_moscow'][a])
    must(free==max(0,raw-pending),'MSK capacity evidence inconsistent')
    native=proof.get('native_reserves',{})
    must(a in native,'Native MS reserve not proven')
    # Preserve both native reserve and accepted-order reserve; any unproven overlap is held.
    native_qty=integer(native[a])
    return raw,pending,native_qty,min(free,max(0,raw-pending-native_qty))
def plan(g,s,source,proof,docs):
    cards=restored_cards(source);total=collections.Counter()
    for d in docs.values():total.update(d['quantities'])
    credit=remaining(s,{'scope':ROOT,'documents':docs})
    locks={a for a, in s.sql('SELECT article FROM stock_sku_locks').fetchall()}
    rows=[]
    for a,q in sorted(total.items()):
        r={'article':a,'returned':q,'already_counted':q-credit.get(a,0),'eligible_credit':credit.get(a,0),'addition':0,'status':'held'}
        rows.append(r)
        if is_furcoat(a) or a in EXPLICIT_HOLDS or policy_blocked(a,2) or g.is_excluded_item(a) or a==COMMON_BELT:
            r.update(reason='owner_exclusion',status='excluded');continue
        if not r['eligible_credit']:
            r.update(reason='previous_distribution_or_potential_write',status='already_counted');continue
        if a in locks:
            r['reason']='active_sku_lock';continue
        try:
            raw,pending,native,available=cap(proof,a)
            r.update(msk=raw,pending=pending,native_reserve=native,available=available)
            if a not in g.eligible_articles(cards[2]):raise Stopped('China card inactive/without photo')
            locations=locations_for_article(g,cards[:3],a,source['warehouses'][:3])
            before=[]
            for i,loc in enumerate(locations):
                if has_card(cards[i],a):
                    must(loc is not None and a in source['fbs'][i],'WB card stock identity unknown')
                    before.append(integer(source['fbs'][i][a]))
                else:
                    must(loc is None and absent_confirmed(cards[i],a,g.cabinet_tokens()[i]),'WB absence not proven')
                    before.append(None)
            must(locations[2] is not None and locations[2]['warehouse']==WH,'Wrong China warehouse')
            oz=source['ozon'];before.append(integer(oz['stocks'][a]) if a in oz['locations'] else None)
            fbo=[sum(integer(c['_fbo_quantity']) for c in cards[i] if g.norm(c.get('vendorCode'))==a) for i in range(3)]
            head=max(0,available-active_total(before));delta=min(r['eligible_credit'],head)
            r.update(before=before,locations=locations,fbo=fbo,headroom=head,addition=delta,after=before[2]+delta,status='planned' if delta else 'held',reason='free_capacity_verified' if delta else 'no_free_capacity')
        except (Stopped,KeyError,ValueError,TypeError) as exc:r.update(reason=str(exc)[:180])
    return rows
def finish_claims(s,docs,status):
    with s.transaction():
        for ident,d in docs.items():
            value={'status':status,'owner_execution_key':ROOT,'fingerprint':d['fingerprint'],'scope':ROOT,'completed_at':time.time()}
            n=s.sql("UPDATE public.telegram_api_cache SET payload=CAST(? AS jsonb),updated_at=now() WHERE cache_key=? AND payload->>'status'='claimed' AND payload->>'owner_execution_key'=?",(canonical(value),SHARED_PREFIX+ident,ROOT)).rowcount
            must(n==1,'Shared return final state was not saved')
def run(s,g):
    data={'status':'reading','started_at':time.time(),'wb_writes':0}
    claimed=False
    try:
        must(root(s,ROOT) is None,'One-time execution already exists; inspect only and never replay')
        m=root(s,MORNING);gz=root(s,MGT)
        must(m and m.get('execution_complete') is True and m.get('msk_execution_complete') is True and not m.get('held_articles') and gz and gz.get('execution_complete') is True and not gz.get('held_articles'),'Morning distribution not fully verified')
        s.db.commit()
        os.environ['STOCK_STORAGE_PROOF_FILE']=os.path.join(os.environ['RUNNER_TEMP'],'owner-return-dec29-proof.json')
        os.environ['STOCK_STORAGE_PROOF_SCOPE']=PREF
        probe={'scope':PREF,'nonce':uuid.uuid4().hex}
        def put_probe(v):data['probe']=v;save(s,PREF,data)
        def get_probe():v=root(s,PREF)['probe'];s.db.commit();return v
        verify_runtime_storage(put_probe,get_probe,probe)
        g.RUN_DEADLINE=time.monotonic()+1200
        last=[time.monotonic()];original_budget=g.check_run_budget;budget_lock=RLock()
        def budget():
            with budget_lock:
                original_budget()
                if time.monotonic()-last[0]>=120:
                    verify_runtime_storage(put_probe,get_probe,probe);last[0]=time.monotonic()
        g.check_run_budget=budget
        shared=SharedRequests(s,budget=g.check_run_budget);g.STOCK_SHARED_ORDERS=shared;g.STOCK_REQUEST_GATE=shared
        g.STOCK_CARD_LIFECYCLE=Lifecycle(g,s,shared);g.STOCK_FURCOAT_ENABLED=True;install(g)
        local={}
        def get(k):
            if k.startswith('wb-pause:') or k=='ozon-stock-cooldown':return shared.get(k)
            v=local.get(k);return v[0] if v and v[1]>time.time() else None
        def put(k,v,ttl):
            if k.startswith('wb-pause:') or k=='ozon-stock-cooldown':shared.put(k,v,ttl)
            else:local[k]=(v,time.time()+ttl)
        g._CACHE_GET=get;g._CACHE_SET=put
        docs_all=approved_docs(g)
        shared_now=shared_claims(s);native=read_ledger(s)
        docs={k:v for k,v in docs_all.items() if k not in shared_now and k not in native.get('documents',{}) and k not in native.get('external_documents',{})}
        s.db.commit()
        overlap={a:{'manual_add':q,'returned':sum(d['quantities'].get(a,0) for d in docs_all.values())} for a,q in MANUAL.items()}
        data.update(documents_all=docs_all,documents=docs,prior_claimed=sorted(set(docs_all)-set(docs)),manual_overlap=overlap)
        save(s,PREF,data)
        print(json.dumps({'stage':'documents_verified','documents':len(docs_all),'units':sum(sum(d['quantities'].values()) for d in docs_all.values()),'manual_overlap':overlap},ensure_ascii=False),flush=True)
        if not docs:
            data.update(status='already_claimed_no_writes');save(s,PREF,data);return data
        scope=set().union(*(set(d['quantities']) for d in docs.values()))
        data['status']='collecting_fresh_capacity';save(s,PREF,data)
        from stock_performance import preflight
        preflight(g,shared,orders=False)
        source=capture(g,scope,m['source']['sales'])
        must(source['warehouses']==[[1863255],[854652],[2126188],[1020001178143000]] and source.get('ozon') is not None and len(source['cards'])==4 and source['unposted_orders'].get('complete') is True,'Unexpected participant or incomplete stock source')
        lc=LiveCapacity(g,lambda:source)
        proof=lc.proof(articles=scope)
        rows=plan(g,s,source,proof,docs)
        # Re-read all movement positions and make an immutable owner claim only after full read-only check.
        must(approved_docs(g)==docs_all,'Return movement changed during preflight')
        data.update(status='planned',rows=rows,capacity_digest=proof['digest'],source_at=source['started'])
        save(s,PREF,data)
        print(json.dumps({'stage':'plan','rows':[{k:v for k,v in r.items() if k in ('article','returned','already_counted','addition','status','reason')} for r in rows]},ensure_ascii=False),flush=True)
        # Before claiming, refresh capacity and compare actual FBS for all planned rows.
        planned=[r for r in rows if r['addition']>0]
        if planned:
            proof=lc.proof(articles={r['article'] for r in planned})
            live=live_stocks(g,source,planned)
            for r in planned:
                a=r['article'];raw,pending,native_qty,available=cap(proof,a)
                for i,b in enumerate(r['before']):
                    if b is not None:must(live.get((a,i))==b,'FBS changed before claim: '+a)
                must(active_total(r['before'])+r['addition']<=available,'Capacity reduced before claim: '+a)
            must(fresh(proof),'Capacity expired before claim')
        require_cloud_lease()
        # One durable transaction: claim all exact documents, root and exact article intents.
        with s.transaction():
            must(root(s,ROOT) is None,'Execution root already exists')
            marks=shared_claims(s);ledger=read_ledger(s)
            for ident,d in docs.items():
                must(ident not in marks and ident not in ledger.get('documents',{}) and ident not in ledger.get('external_documents',{}),'Return document already owned')
                marker={'status':'claimed','owner_execution_key':ROOT,'scope':ROOT,'fingerprint':d['fingerprint'],'claimed_at':time.time()}
                n=s.sql("INSERT INTO public.telegram_api_cache(cache_key,payload,expires_at,updated_at) VALUES (?,CAST(? AS jsonb),'2036-10-25 00:00:00+00',now()) ON CONFLICT(cache_key) DO NOTHING",(SHARED_PREFIX+ident,canonical(marker))).rowcount
                must(n==1,'Document claim collision')
            for r in planned:
                a=r['article'];rid=ROOT+':sku:'+digest(a);r['run']=rid
                target=list(r['before']);target[2]=r['after']
                op={'cabinet':2,'before':r['before'][2],'target':r['after'],'location':r['locations'][2]}
                snap={'article':a,'batch_scope':ROOT,'owner_return_documents':sorted(docs),'moscow_source_stock':r['msk'],'moscow_available_stock':r['available'],'observed_at':proof['observed_at']}
                p={'article':a,'before':r['before'],'target':target,'operations':[op],'policy':'owner-exact-return-dec29-v1'}
                s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?)',(rid,canonical(snap),canonical(p),digest(p),'cloud',time.time()))
                n=s.sql('INSERT INTO stock_sku_locks VALUES(?,?) ON CONFLICT(article) DO NOTHING',(a,rid)).rowcount;must(n==1,'Article lock collision')
                s.sql('INSERT INTO stock_operations VALUES(?,?,?,?,?)',(rid,0,canonical(op),'prepared','prepared'));s.event(rid,0,'prepared',{'owner_return':ROOT})
            data.update(status='claimed',rows=rows,claimed_at=time.time())
            s.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?)',(ROOT,canonical(data),'{}',digest({}),'technical-no-executor',time.time()))
        claimed=True
        cache=CachedStore(s);token=g.cabinet_tokens()[2];url=g.WB_MARKET+'/api/v3/stocks/'+str(WH)
        for start in range(0,len(planned),10):
            batch=planned[start:start+10];require_cloud_lease()
            # Fresh obligations and all four FBS channels before each actual write.
            p=lc.proof(articles={r['article'] for r in batch})
            live=live_stocks(g,source,batch)
            items=[]
            for r in batch:
                a=r['article'];_,_,_,available=cap(p,a)
                must(active_total(r['before'])+r['addition']<=available,'Capacity changed before dispatch: '+a)
                for i,b in enumerate(r['before']):
                    if b is not None:must(live.get((a,i))==b,'Stock changed before dispatch: '+a)
                must(time.time()-source['started']<=1800,'Catalog expired')
                items.append((r['run'],0,cache.operations(r['run'])[0][1]))
            must(fresh(p),'Capacity expired before dispatch')
            data['wb_writes']+=1;data['status']='dispatching';save(s,ROOT,data)
            try:
                with group_intent(cache,items,token,WH) as body:
                    g.api('PUT',url,token,json={'stocks':body})
                values=delayed_readback(g,url,token,items)
                for r,item in zip(batch,items):
                    actual=values.get(r['locations'][2]['chrtId'])
                    if actual==r['after']:
                        mark(cache,[item],'sent','confirmed',{(item[0],0):{'actual':actual}})
                        r.update(status='confirmed',actual=actual)
                        with s.transaction():s.sql('DELETE FROM stock_sku_locks WHERE article=? AND owner_run=?',(r['article'],r['run']))
                    else:
                        mark(cache,[item],'sent','uncertain',{(item[0],0):{'actual':actual,'no_resend':True}})
                        r.update(status='uncertain',actual=actual)
                save(s,ROOT,data)
                must(all(r['status']=='confirmed' for r in batch),'WB readback mismatch, no replay')
            except BaseException:
                for r,item in zip(batch,items):
                    state=s.operations(item[0])[0][2]
                    if state=='sent':mark(cache,[item],'sent','uncertain',{})
                    if state in ('sent','uncertain'):r['status']='uncertain'
                raise
        data.update(status='verified',completed_at=time.time(),quantity_added=sum(r['addition'] for r in rows if r['status']=='confirmed'))
        save(s,ROOT,data);finish_claims(s,docs,'verified')
        print(json.dumps({'stage':'verified','quantity_added':data['quantity_added'],'positions':sum(r['status']=='confirmed' for r in rows),'wb_writes':data['wb_writes']},ensure_ascii=False),flush=True)
        return data
    except BaseException as exc:
        data.update(status='uncertain_or_held' if claimed else 'blocked_before_claim',reason=str(exc)[:250],completed_at=time.time())
        if claimed:
            # Release only definitely-unsent intents; no sent/uncertain operation can be replayed.
            for r in data.get('rows',[]):
                if 'run' not in r:continue
                state=s.operations(r['run'])[0][2]
                if state=='prepared':
                    s.transition(r['run'],0,'prepared','invalidated',{'reason':'owner return stopped before send'})
                    with s.transaction():s.sql('DELETE FROM stock_sku_locks WHERE article=? AND owner_run=?',(r['article'],r['run']))
                    r.update(status='held',reason='not_sent_after_safety_stop')
            data['quantity_added']=sum(r['addition'] for r in data.get('rows',[]) if r.get('status')=='confirmed')
            save(s,ROOT,data)
            finish_claims(s,data['documents'],'uncertain')
        else:save(s,PREF,data)
        print(json.dumps({'stage':data['status'],'reason':data['reason'],'wb_writes':data['wb_writes']},ensure_ascii=False),flush=True)
        raise
def main():
    must(datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d')=='2026-12-30' and datetime.now(timezone(timedelta(hours=3))).hour<20,'Owner return one-time morning window closed')
    must(os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main' and os.environ['GITHUB_RUN_ATTEMPT']=='1','One-time approved workflow only')
    import tg_agent_new as g
    with cloud_writer(runtime_db()):
        with runtime_db() as db:
            s=Store(db,postgres=True)
            result=run(s,g)
            seal('owner-return-dec29',result)
if __name__=='__main__':
    try:main()
    except BaseException as exc:
        seal('owner-return-dec29-error',error(exc));raise SystemExit(1)
