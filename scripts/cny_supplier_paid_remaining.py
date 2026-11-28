"""Reconcile supplier paid totals using private configuration and immutable checkpoints."""
import sys,time
import cny_all_remaining_refs_apply as a
from cny_journal_clean_get import JournalTransport
b=a.b;m=a.m;r=a.r
Q='supplier_paid_remaining_20261128:'
def save(db,k,v): b.put(db,Q+k,v)
def load(db,k): return db.get(b.ROOT+Q+k)
def ref(d): return m.href(d).split('?')[0]
def main():
 t=JournalTransport();db=m.Cache(t);cfg=load(db,'config:v1')
 assert cfg and cfg['authorized'] and cfg['scope']=='supplier_paid_references_only' and cfg['preserve_nominal_amounts']
 assert not load(db,'result:v1'),'Completed result exists; inspect rather than rerun'
 cc=b.fullrows(t,'entity/currency');base=next(c for c in cc if c.get('default'))
 assert base['isoCode']=='CNY' and b.D(base['rate'])==1
 iso={ref(c):c['isoCode'] for c in cc}
 orders=b.fullrows(t,'entity/purchaseorder')
 pays={}
 for typ in ('paymentout','cashout'):
  for d in b.fullrows(t,'entity/'+typ): pays[ref(d)]=(typ,d)
 excluded=[];ready=[];review=[];correct=[]
 for o in orders:
  if o['name'] in cfg['exclude_names']:
   excluded.append({'id':o['id'],'name':o['name']});continue
  refs={ref(p) for p in o.get('payments',[])}
  refs|={k for k,(typ,p) in pays.items() if any(ref(op)==ref(o) for op in p.get('operations',[]))}
  pp=[pays[k] for k in sorted(refs) if k in pays]
  info={'id':o['id'],'name':o['name'],'sum':o['sum'],'paid_before':o.get('payedSum',0),'received':o.get('shippedSum',0),'payments':[{'type':typ,'id':p['id'],'name':p['name'],'sum':p['sum'],'rate':p.get('rate')} for typ,p in pp]}
  reasons=[]
  if len(pp)!=len(refs):reasons.append('payment_reference_unresolved')
  if not pp:
   if b.D(o.get('payedSum'))==0: correct.append({**info,'category':'no_payments'})
   else:review.append({**info,'reasons':['paid_without_payment_references']})
   continue
  if r.currency(o)!=ref(base) or b.D(o['rate'].get('value',1))!=1:reasons.append('order_currency_not_normalized')
  for typ,p in pp:
   ops=p.get('operations',[])
   if len(ops)!=1 or ref(ops[0])!=ref(o) or b.D(ops[0].get('linkedSum'))!=b.D(p['sum']):reasons.append('shared_partial_or_indirect_payment')
   if iso.get(r.currency(p))!='CNY' or b.D(p.get('rate',{}).get('value',1)) not in (1,12):reasons.append('unexpected_payment_currency')
   if not p.get('applicable',False):reasons.append('unposted_payment')
  total=sum((b.D(p['sum']) for typ,p in pp),b.D(0))
  info['nominal_payment_total']=str(total)
  if total!=b.D(o['sum']): reasons.append('nominal_payment_total_differs_from_order')
  changes=[(typ,p) for typ,p in pp if r.currency(p)!=ref(base) or b.D(p['rate'].get('value',1))!=1]
  if reasons:review.append({**info,'reasons':sorted(set(reasons))})
  elif changes: ready.append(info)
  elif b.D(o.get('payedSum'))==total:correct.append({**info,'category':'already_correct'})
  else:review.append({**info,'reasons':['derived_paid_mismatch_without_currency_cause']})
 audit={'at':m.now(),'orders_total':len(orders),'excluded':excluded,'ready':ready,'review':review,'correct':correct}
 save(db,'audit:v1',audit)
 verified=[]
 for info in ready:
  oid=info['id'];key='order:'+oid
  old=load(db,key+':snapshot')
  order=r.live(t,'purchaseorder',[oid])[oid]
  pp={}
  for p in info['payments']:
   pp[p['id']]=(p['type'],r.live(t,p['type'],[p['id']])[p['id']])
  if old:
   # Never replay a prior attempt, even if the request outcome is uncertain.
   before=old['payments'];order_before=old['order'];supplies=old['supplies']
   for pid,(typ,p) in pp.items():
    assert r.currency(p)==ref(base) and b.D(p['rate'].get('value',1))==1,'Prior attempt unresolved; stop without replay'
  else:
   assert not any(db.get(b.ROOT+a.P+Q+key+':'+pid+':intent') for pid in pp)
   assert b.D(order['sum'])==b.D(info['sum']) and order.get('shippedSum',0)==info['received']
   before={};bodies={}
   for pid,(typ,p) in pp.items():
    source=next(x for x in info['payments'] if x['id']==pid)
    assert p['sum']==source['sum'] and p['rate']==source['rate'],'Payment changed since audit'
    ops=p.get('operations',[])
    assert len(ops)==1 and ref(ops[0])==ref(order) and b.D(ops[0]['linkedSum'])==b.D(p['sum'])
    before[pid]={'type':typ,'document':p}
    if r.currency(p)!=ref(base) or b.D(p['rate'].get('value',1))!=1:bodies[pid]=a.body(p,base,typ)
   sids=[ref(s).rsplit('/',1)[1] for s in order.get('supplies',[])]
   supplies=r.live(t,'supply',sids) if sids else {}
   order_before=order
   snap={'at':m.now(),'order':order_before,'payments':before,'supplies':supplies,'bodies':bodies}
   save(db,key+':snapshot',snap)
   assert load(db,key+':snapshot')==snap
   for pid,body in bodies.items():
    typ=before[pid]['type']
    fresh=r.live(t,typ,[pid])[pid]
    assert a.signature(fresh,typ)==a.signature(before[pid]['document'],typ)
    a.write(db,typ,[body],Q+key+':'+pid)
    z=r.live(t,typ,[pid])[pid]
    a.invariant(before[pid]['document'],z,typ)
    assert r.currency(z)==ref(base) and b.D(z['rate'].get('value',1))==1,'Write unresolved; stop'
  after={}
  for pid,item in before.items():
   typ=item['type'];z=r.live(t,typ,[pid])[pid]
   a.invariant(item['document'],z,typ)
   assert r.currency(z)==ref(base) and b.D(z['rate'].get('value',1))==1
   after[pid]=z
  for attempt in range(6):
   final=r.live(t,'purchaseorder',[oid])[oid]
   if b.D(final.get('payedSum'))==b.D(final['sum']):break
   time.sleep(5)
  a.invariant(order_before,final,'purchaseorder')
  assert final.get('shippedSum',0)==order_before.get('shippedSum',0)
  assert b.D(final['payedSum'])==b.D(final['sum'])
  ss=r.live(t,'supply',list(supplies)) if supplies else {}
  for sid,z in ss.items():
   a.invariant(supplies[sid],z,'supply')
   assert a.signature(supplies[sid],'supply')==a.signature(z,'supply')
  result={**info,'status':'verified','at':m.now(),'paid_after':final['payedSum'],'changed_payments':len(old['bodies'] if old else bodies),'preserved':True}
  save(db,key+':readback',{'order':final,'payments':after,'supplies':ss})
  save(db,key+':result',result)
  verified.append(result)
  save(db,'progress:v1',{'at':m.now(),'verified':len(verified),'total':len(ready)})
  print('Supplier payment reference checkpoint verified.',flush=True)
 save(db,'result:v1',{'at':m.now(),'status':'verified','orders_total':len(orders),'excluded':excluded,'correct':correct,'verified':verified,'review':review,'nominal_prices_quantities_stores_preserved':True})
 print('Supplier paid reconciliation finished; exceptions retained privately.',flush=True)
if __name__=='__main__':
 try: main()
 except Exception as e:
  try: save(m.Cache(JournalTransport()),'error:v1',{'at':m.now(),'status':'stopped','reason':str(e)})
  except Exception: pass
  print('Stopped; inspect private checkpoint before retry.',flush=True);sys.exit(1)
