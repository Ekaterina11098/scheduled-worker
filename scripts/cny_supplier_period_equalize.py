"""Equalize privately authorized historical supplier orders; preserve stock and document structure."""
import copy,sys,time
from decimal import ROUND_FLOOR
import cny_all_remaining_refs_apply as a
from cny_journal_clean_get import JournalTransport
b=a.b;m=a.m;r=a.r
Q='supplier_period_equalize_20261128:'
def save(db,k,v):b.put(db,Q+k,v)
def ref(d):return m.href(d).split('?')[0]
def minor(x):return b.D(x)
def totals(d):return {'sum':d.get('sum'),'paid':d.get('payedSum',0),'received':d.get('shippedSum',0)}
def factor(doc,p):
 f=minor(p['quantity'])*(100-minor(p.get('discount')))/100
 if doc.get('vatEnabled') and not doc.get('vatIncluded') and p.get('vatEnabled',True):f*=1+minor(p.get('vat'))/100
 return f
def solve(ss,delta):
 if delta==0:return None
 choices=[]
 for sid,d in ss.items():
  rows=r.rows(d)
  if sum((b.R(minor(x['price'])*factor(d,x)) for x in rows),minor(0))!=minor(d['sum']):continue
  for ix,p in enumerate(rows):
   f=factor(d,p)
   if f<=0 or minor(p['price'])!=b.R(minor(p['price'])):continue
   need=(b.R(minor(p['price'])*f)+delta)/f
   floor=int(need.to_integral_value(rounding=ROUND_FLOOR))
   for price in range(max(0,floor-2),max(0,floor+3)):
    if b.R(minor(price)*f)-b.R(minor(p['price'])*f)==delta:
     choices.append((abs(minor(price)-minor(p['price'])),sid,ix,int(price),p['id']))
 return min(choices) if choices else None
def live_pay(t,items):
 out={}
 for typ in ('paymentout','cashout'):
  ids=[i for i,p in items.items() if p['type']==typ]
  for off in range(0,len(ids),100):out.update({i:{'type':typ,'document':d} for i,d in r.live(t,typ,ids[off:off+100]).items()})
 return out
def main():
 t=JournalTransport();db=m.Cache(t);cfg=db.get(b.ROOT+Q+'config:v1')
 assert cfg and cfg['authorized'] and cfg['scope']=='supplier_orders_2024_2025_order_total_authoritative'
 assert cfg['preserve_quantities_rows_stores'] and cfg['unit_price_decimals']==2 and cfg['no_new_documents']
 assert not db.get(b.ROOT+Q+'audit:v1'),'Existing batch; reconcile checkpoints instead of replay'
 cc=b.fullrows(t,'entity/currency');base=next(x for x in cc if x.get('default'));assert base['isoCode']=='CNY' and minor(base['rate'])==1
 iso={ref(x):x['isoCode'] for x in cc}
 headers=[o for o in b.fullrows(t,'entity/purchaseorder') if o['moment'][:4] in cfg['years']]
 catalogue={}
 for typ in ('paymentout','cashout'):
  for p in b.fullrows(t,'entity/'+typ):catalogue[ref(p)]={'type':typ,'document':p}
 plans=[];exceptions=[];correct=[]
 for index,h in enumerate(headers):
  oid=h['id'];o=r.live(t,'purchaseorder',[oid])[oid];target=minor(o['sum']);reasons=[]
  info={'id':oid,'name':o['name'],'moment':o['moment'],'before':totals(o)}
  if r.currency(o)!=ref(base) or minor(o['rate'].get('value',1))!=1:reasons.append('order_currency_requires_review')
  sids=[ref(x).rsplit('/',1)[1] for x in o.get('supplies',[])]
  ss=r.live(t,'supply',sids) if sids else {}
  pref={ref(x) for x in o.get('payments',[])}
  pref|={k for k,v in catalogue.items() if any(ref(op)==ref(o) for op in v['document'].get('operations',[]))}
  pay={v['document']['id']:v for k,v in catalogue.items() if k in pref}
  if len(pref)!=len(pay):reasons.append('unresolved_payment_reference')
  if not pay and target!=0:reasons.append('no_payment_document')
  if not ss and target!=0:reasons.append('no_receipt_document')
  for sid,d in ss.items():
   if ref(d.get('purchaseOrder',{}))!=ref(o) or not d.get('applicable'):reasons.append('receipt_link_or_posting_requires_review')
   if r.currency(d)!=ref(base) or minor(d['rate'].get('value',1))!=1:reasons.append('receipt_currency_requires_review')
  if sum((minor(d['sum']) for d in ss.values()),minor(0))!=minor(o.get('shippedSum')):reasons.append('receipt_aggregate_requires_review')
  for item in pay.values():
   p=item['document'];ops=p.get('operations',[])
   if len(ops)!=1 or ref(ops[0])!=ref(o) or minor(ops[0].get('linkedSum'))!=minor(p['sum']):reasons.append('shared_partial_or_indirect_payment')
   if not p.get('applicable'):reasons.append('unposted_payment')
   if iso.get(r.currency(p))!='CNY' or minor(p['rate'].get('value',1)) not in (1,12):reasons.append('payment_currency_requires_review')
   if minor(p.get('vatSum'))!=0:reasons.append('payment_vat_requires_review')
  ptotal=sum((minor(x['document']['sum']) for x in pay.values()),minor(0));pdelta=target-ptotal
  adjustment=None
  if pdelta:
   eligible=sorted(pay,key=lambda i:(minor(pay[i]['document']['sum']),pay[i]['document']['moment']),reverse=True)
   if not eligible or minor(pay[eligible[0]]['document']['sum'])+pdelta<0:reasons.append('payment_adjustment_not_feasible')
   else:adjustment={'id':eligible[0],'delta':int(pdelta)}
  sdelta=target-minor(o.get('shippedSum'));choice=solve(ss,sdelta)
  if sdelta and choice is None:reasons.append('exact_receipt_target_unreachable_with_one_two_decimal_price')
  if reasons:
   exceptions.append({**info,'reasons':sorted(set(reasons)),'payment_total':str(ptotal),'receipt_delta':str(sdelta)})
  elif target==minor(o.get('payedSum'))==minor(o.get('shippedSum')) and not adjustment and all(r.currency(v['document'])==ref(base) and minor(v['document']['rate'].get('value',1))==1 for v in pay.values()):
   correct.append(info)
  else:
   plan={**info,'target':int(target),'payment_adjustment':adjustment,'receipt_choice':[str(choice[0]),*choice[1:]] if choice else None}
   save(db,'plan:'+oid,{'at':m.now(),'plan':plan,'order':o,'supplies':ss,'payments':pay})
   plans.append(plan)
  save(db,'audit_progress:v1',{'at':m.now(),'checked':index+1,'total':len(headers),'ready':len(plans),'exceptions':len(exceptions),'correct':len(correct)})
 save(db,'audit:v1',{'at':m.now(),'total':len(headers),'plans':plans,'exceptions':exceptions,'correct':correct})
 stock=a.h.warehouse(t);save(db,'stock_before:v1',{'at':m.now(),'stock':stock})
 completed=[]
 for idx,plan in enumerate(plans):
  oid=plan['id'];key='order:'+oid
  assert not db.get(b.ROOT+Q+key+':snapshot'),'Existing preparation; stop without replay'
  previous=db.get(b.ROOT+Q+'plan:'+oid)
  o=r.live(t,'purchaseorder',[oid])[oid];ss=r.live(t,'supply',list(previous['supplies'])) if previous['supplies'] else {}
  pay=live_pay(t,previous['payments'])
  assert a.signature(o,'purchaseorder')==a.signature(previous['order'],'purchaseorder') and totals(o)==totals(previous['order'])
  for i,z in ss.items():assert a.signature(z,'supply')==a.signature(previous['supplies'][i],'supply')
  for i,x in pay.items():assert a.signature(x['document'],x['type'])==a.signature(previous['payments'][i]['document'],x['type'])
  goals={};requests=[];changes=[]
  for pid,item in pay.items():
   typ=item['type'];p=item['document'];g=copy.deepcopy(p);body=a.body(p,base,typ);g['rate']=body['rate']
   adj=plan['payment_adjustment']
   if adj and adj['id']==pid:
    new=int(minor(p['sum'])+adj['delta']);body['sum']=new;body['operations'][0]['linkedSum']=new;g['sum']=new;g['operations'][0]['linkedSum']=new
    changes.append({'type':typ,'id':pid,'name':p['name'],'old_sum':p['sum'],'new_sum':new})
   goals[pid]={'type':typ,'document':g}
   if a.signature(p,typ)!=a.signature(g,typ):requests.append({'type':typ,'id':pid,'body':body})
  sgoals=copy.deepcopy(ss);choice=plan['receipt_choice']
  if choice:
   _,sid,ix,price,rowid=choice
   old=ss[sid];body=a.body(old,base,'supply');body.pop('rate')
   assert body['positions'][ix]['id']==rowid;body['positions'][ix]['price']=price
   g=sgoals[sid];oldprice=r.rows(g)[ix]['price'];r.rows(g)[ix]['price']=price
   g['sum']=int(minor(old['sum'])+minor(plan['target'])-minor(o['shippedSum']))
   requests.append({'type':'supply','id':sid,'body':body})
   changes.append({'type':'supply','id':sid,'name':old['name'],'row_id':rowid,'quantity':r.rows(g)[ix]['quantity'],'old_price':oldprice,'new_price':price,'old_sum':old['sum'],'new_sum':g['sum']})
  snapshot={'at':m.now(),'order':o,'supplies':ss,'payments':pay,'supply_goals':sgoals,'payment_goals':goals,'requests':requests,'changes':changes}
  save(db,key+':snapshot',snapshot);assert db.get(b.ROOT+Q+key+':snapshot')==snapshot
  for request in requests:
   typ=request['type'];did=request['id'];source=ss[did] if typ=='supply' else pay[did]['document']
   fresh=r.live(t,typ,[did])[did];assert a.signature(source,typ)==a.signature(fresh,typ)
   a.write(db,typ,[request['body']],Q+key+':'+did)
   z=r.live(t,typ,[did])[did];expected=sgoals[did] if typ=='supply' else goals[did]['document']
   a.invariant(expected,z,typ);assert a.signature(expected,typ)==a.signature(z,typ),'Unresolved write; no replay'
  finalss=r.live(t,'supply',list(ss)) if ss else {};finalpay=live_pay(t,pay)
  for i,z in finalss.items():a.invariant(sgoals[i],z,'supply');assert a.signature(sgoals[i],'supply')==a.signature(z,'supply')
  for i,item in finalpay.items():
   typ=item['type'];z=item['document'];a.invariant(goals[i]['document'],z,typ);assert a.signature(goals[i]['document'],typ)==a.signature(z,typ)
  for attempt in range(6):
   final=r.live(t,'purchaseorder',[oid])[oid]
   if minor(final['sum'])==minor(final['payedSum'])==minor(final['shippedSum']):break
   time.sleep(5)
  a.invariant(o,final,'purchaseorder')
  assert minor(final['sum'])==minor(final['payedSum'])==minor(final['shippedSum'])==minor(plan['target'])
  result={'at':m.now(),'status':'verified','id':oid,'name':o['name'],'before':totals(o),'after':totals(final),'changes':changes,'rows_quantities_stores_preserved':True}
  save(db,key+':readback',{'order':final,'supplies':finalss,'payments':finalpay})
  save(db,key+':result',result);completed.append(result)
  save(db,'progress:v1',{'at':m.now(),'verified':len(completed),'total':len(plans)})
  print('Historical supplier order checkpoint verified.',flush=True)
 stock_after=a.h.warehouse(t)
 save(db,'stock_after:v1',{'at':m.now(),'stock':stock_after})
 same=stock_after==stock
 save(db,'result:v1',{'at':m.now(),'status':'verified' if same else 'stock_reconciliation_required','total_orders':len(headers),'completed':completed,'correct':correct,'exceptions':exceptions,'all_warehouse_quantities_unchanged':same})
 print('Historical supplier order reconciliation finished; private results and exceptions saved.',flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:
  try:save(m.Cache(JournalTransport()),'error:v1',{'at':m.now(),'status':'stopped','reason':str(e)})
  except Exception:pass
  print('Stopped; reconcile private checkpoints before retry.',flush=True);sys.exit(1)
