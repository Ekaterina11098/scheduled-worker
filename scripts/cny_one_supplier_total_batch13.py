"""One explicitly authorized supplier payment adjustment; no item or stock mutations."""
import copy,sys,time
import cny_all_remaining_refs_apply as a
from cny_journal_clean_get import JournalTransport
b=a.b;m=a.m;r=a.r
Q='one_supplier_total_batch13_20261128:'
def save(db,k,v): b.put(db,Q+k,v)
def main():
 t=JournalTransport();db=m.Cache(t)
 cfg=db.get(b.ROOT+Q+'config:v1')
 assert cfg and cfg['authorized'] and cfg['scope']=='one_supplier_payment_total_correction'
 assert not db.get(b.ROOT+Q+'result:v1')
 assert db.get(b.ROOT+'supplier_paid_remaining_20261128:result:v1')['status']=='verified'
 oid=cfg['order_id'];ids=list(cfg['payments'])
 before=r.live(t,'paymentout',ids);order=r.live(t,'purchaseorder',[oid])[oid]
 cc=b.fullrows(t,'entity/currency');base=next(c for c in cc if c.get('default'))
 assert base['isoCode']=='CNY' and b.D(base['rate'])==1
 iso={m.href(c):c['isoCode'] for c in cc}
 assert order['sum']==cfg['expected_total'] and r.currency(order)==m.href(base)
 assert sum(x['after'] for x in cfg['payments'].values())==cfg['expected_total']
 sids=[m.href(x).split('?')[0].rsplit('/',1)[1] for x in order.get('supplies',[])]
 supplies=r.live(t,'supply',sids) if sids else {}
 desired={};bodies={}
 for i,d in before.items():
  rule=cfg['payments'][i]
  assert d['sum']==rule['before'] and iso[r.currency(d)]=='CNY'
  assert b.D(d['rate'].get('value',1)) in (1,12)
  assert b.D(d.get('vatSum'))==0,'Nonzero VAT requires separate agreement'
  ops=d.get('operations',[])
  assert len(ops)==1 and m.href(ops[0]).split('?')[0]==m.MS+'entity/purchaseorder/'+oid and ops[0]['linkedSum']==d['sum']
  q=a.body(d,base,'paymentout');q['sum']=rule['after'];q['operations'][0]['linkedSum']=rule['after']
  g=copy.deepcopy(d);g['sum']=rule['after'];g['rate']=q['rate'];g['operations'][0]['linkedSum']=rule['after']
  desired[i]=g
  if a.signature(d,'paymentout')!=a.signature(g,'paymentout'):bodies[i]=q
 assert not db.get(b.ROOT+Q+'snapshot:v1'),'Existing preparation: reconcile without replay'
 snapshot={'at':m.now(),'before':before,'order':order,'supplies':supplies,'desired':desired,'bodies':bodies}
 save(db,'snapshot:v1',snapshot)
 assert db.get(b.ROOT+Q+'snapshot:v1')==snapshot
 for i,q in bodies.items():
  fresh=r.live(t,'paymentout',[i])[i]
  assert a.signature(fresh,'paymentout')==a.signature(before[i],'paymentout')
  a.write(db,'paymentout',[q],Q+i)
  after=r.live(t,'paymentout',[i])[i]
  a.invariant(desired[i],after,'paymentout')
  assert a.signature(desired[i],'paymentout')==a.signature(after,'paymentout'),'Write outcome unresolved'
 after=r.live(t,'paymentout',ids)
 for i,z in after.items():
  a.invariant(desired[i],z,'paymentout')
  assert a.signature(desired[i],'paymentout')==a.signature(z,'paymentout')
 for attempt in range(6):
  final=r.live(t,'purchaseorder',[oid])[oid]
  if final['payedSum']==cfg['expected_total']:break
  time.sleep(5)
 a.invariant(order,final,'purchaseorder')
 assert final['payedSum']==cfg['expected_total'] and final.get('shippedSum')==order.get('shippedSum')
 ss=r.live(t,'supply',list(supplies)) if supplies else {}
 for i,z in ss.items():
  a.invariant(supplies[i],z,'supply');assert a.signature(supplies[i],'supply')==a.signature(z,'supply')
 save(db,'readback:v1',{'at':m.now(),'order':final,'payments':after,'supplies':ss})
 save(db,'result:v1',{'at':m.now(),'status':'verified','order_id':oid,'sum':final['sum'],'paid':final['payedSum'],'received':final.get('shippedSum'),'payments':{i:{'name':z['name'],'before':before[i]['sum'],'after':z['sum']} for i,z in after.items()},'order_receipts_prices_quantities_stores_preserved':True})
 print('Authorized supplier payment total and references verified; items and stores preserved.')
if __name__=='__main__':
 try:main()
 except Exception as e:
  try:save(m.Cache(JournalTransport()),'error:v1',{'at':m.now(),'reason':str(e),'status':'stopped'})
  except Exception:pass
  print('Stopped; inspect private checkpoint before any retry.');sys.exit(1)
