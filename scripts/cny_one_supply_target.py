"""Explicit single receipt price correction with immutable quantities and document links."""
import copy,sys,time
import cny_all_remaining_refs_apply as a
from cny_journal_clean_get import JournalTransport
b=a.b;m=a.m;r=a.r
Q='one_supply_target_20261128:'
def save(db,k,v):b.put(db,Q+k,v)
def main():
 t=JournalTransport();db=m.Cache(t);cfg=db.get(b.ROOT+Q+'config:v1')
 assert cfg and cfg['authorized'] and cfg['scope']=='one_supply_price_adjustment'
 assert not db.get(b.ROOT+Q+'snapshot:v1'),'Existing preparation; inspect before replay'
 oid=cfg['order_id'];sid=cfg['supply_id']
 order=r.live(t,'purchaseorder',[oid])[oid]
 assert order['sum']==order['payedSum']==cfg['target_order'] and order['shippedSum']==cfg['old_received']
 sids=[m.href(x).split('?')[0].rsplit('/',1)[1] for x in order.get('supplies',[])]
 assert sid in sids
 supplies=r.live(t,'supply',sids);doc=supplies[sid]
 assert doc['sum']==cfg['old_sum'] and m.href(doc['purchaseOrder']).split('?')[0]==m.MS+'entity/purchaseorder/'+oid
 cc=b.fullrows(t,'entity/currency');base=next(x for x in cc if x.get('default'))
 assert base['isoCode']=='CNY' and b.D(base['rate'])==1
 assert r.currency(doc)==m.href(base) and b.D(doc['rate'].get('value',1))==1
 rows=r.rows(doc);selected=next(x for x in rows if x['id']==cfg['row_id'])
 assert selected['price']==cfg['old_price'] and selected['quantity']==cfg['quantity']
 assert b.D(selected.get('discount'))==0 and b.D(selected.get('vat'))==0
 assert (cfg['new_price']-cfg['old_price'])*cfg['quantity']==cfg['new_sum']-cfg['old_sum']==cfg['target_order']-cfg['old_received']
 pids=[m.href(x).split('?')[0].rsplit('/',1)[1] for x in order.get('payments',[])]
 payments=r.live(t,'paymentout',pids) if pids else {}
 stock=a.h.warehouse(t)
 body=a.body(doc,base,'supply')
 for x in body['positions']:
  if x['id']==cfg['row_id']:x['price']=cfg['new_price']
 # Preserve the already verified rate object as well as all other prices.
 body.pop('rate')
 goal=copy.deepcopy(doc);goal['sum']=cfg['new_sum']
 next(x for x in r.rows(goal) if x['id']==cfg['row_id'])['price']=cfg['new_price']
 save(db,'snapshot:v1',{'at':m.now(),'order':order,'supplies':supplies,'payments':payments,'stock':stock,'body':body,'goal':goal})
 assert db.get(b.ROOT+Q+'snapshot:v1')['body']==body
 fresh=r.live(t,'supply',[sid])[sid];assert a.signature(fresh,'supply')==a.signature(doc,'supply')
 a.write(db,'supply',[body],Q+'write')
 after=r.live(t,'supply',sids)
 for i,z in after.items():
  expected=goal if i==sid else supplies[i]
  a.invariant(expected,z,'supply')
  assert a.signature(expected,'supply')==a.signature(z,'supply'),'Receipt differs from approved target'
 for attempt in range(6):
  final=r.live(t,'purchaseorder',[oid])[oid]
  if final['shippedSum']==cfg['target_order']:break
  time.sleep(5)
 a.invariant(order,final,'purchaseorder')
 assert final['sum']==final['payedSum']==final['shippedSum']==cfg['target_order']
 pp=r.live(t,'paymentout',pids) if pids else {}
 for i,z in pp.items():
  a.invariant(payments[i],z,'paymentout');assert a.signature(payments[i],'paymentout')==a.signature(z,'paymentout')
 assert a.h.warehouse(t)==stock,'Stock changed during operation; reconcile external movements'
 save(db,'readback:v1',{'at':m.now(),'order':final,'supplies':after,'payments':pp})
 save(db,'result:v1',{'at':m.now(),'status':'verified','sum':final['sum'],'paid':final['payedSum'],'received':final['shippedSum'],'supply_id':sid,'supply_name':doc['name'],'row_id':cfg['row_id'],'old_price':cfg['old_price'],'new_price':cfg['new_price'],'quantity':cfg['quantity'],'adjustment':cfg['new_sum']-cfg['old_sum'],'all_stock_quantities_rows_stores_preserved':True})
 print('Approved single receipt price and supplier received total verified; warehouse quantities preserved.')
if __name__=='__main__':
 try:main()
 except Exception as e:
  try:save(m.Cache(JournalTransport()),'error:v1',{'at':m.now(),'status':'stopped','reason':str(e)})
  except Exception:pass
  print('Stopped; reconcile private checkpoint before any retry.');sys.exit(1)
