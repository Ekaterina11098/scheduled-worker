"""Apply one owner-requested buyer order and shipment, with exact private plan."""
import collections,decimal,hashlib,json,os,sys,time
sys.path.insert(0,'scripts')
import fbs_document_chain as m
ROOT='sale:smolyuk:20261228:256ba1017897:'
D=decimal.Decimal

def href(x):return m.href(x).split('?')[0]
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def composition(rows):
 c=collections.Counter()
 for r in rows:
  assert r.get('discount',0)==0 and r.get('vat',0)==0
  c[(href(r['assortment']),D(str(r['price'])))]+=D(str(r['quantity']))
 return c

class Restricted(m.Transport):
 plan=None
 bodies={}
 own=set()
 def request(self,base,path,method='GET',body=None,params=None):
  if base==m.WB:raise m.Stop('WB outside requested sale')
  if base==m.MS and method!='GET':
   assert self.plan and self.plan['store_name']=='ИП Смолюк ВИ'
   assert href(self.plan['store']).endswith('/e80a0377-6ef4-11f1-0a80-15100046ec16')
   assert href(self.plan['organization']).endswith('/61c199c8-fd78-11ee-0a80-1479002a9f95')
   assert href(self.plan['currency']).endswith('/3c67e3a6-f25d-11ee-0a80-0c6f000a027f')
   if method=='POST' and path in ('entity/customerorder','entity/demand'):
    kind=path.split('/')[1];assert body==self.bodies[kind],'Create body differs from frozen plan'
    for field in ('store','organization','agent'):assert href(body[field])==href(self.plan[field])
    assert body['moment']==self.plan['moment']
    assert composition(body['positions'])==composition(self.plan['positions'])
    assert body['rate']=={'currency':self.plan['currency'],'value':1}
    assert body['externalCode']==self.plan['external_code']+'-'+kind
    assert body['applicable'] is (kind=='customerorder')
    if kind=='demand':assert 'entity/customerorder/'+href(body['customerOrder']).rsplit('/',1)[1] in self.own
   elif method=='PUT' and path in self.own:assert body=={'applicable':True}
   else:raise m.Stop('Mutation outside new buyer order and shipment')
  return super().request(base,path,method,body,params)

def main():
 t=Restricted();c=m.Cache(t);plan=c.get(ROOT+'plan');cfg=c.get(ROOT+'input')
 assert plan and plan['status']=='ready' and cfg['warehouse_name']=='ИП Смолюк ВИ' and plan['store_name']==cfg['warehouse_name']
 assert plan['source_sha256']==cfg['source_sha256'] and plan['quantity']==49 and plan['sum_minor']==655750
 assert sum(x['quantity'] for x in plan['positions'])==49 and sum(x['quantity']*x['price'] for x in plan['positions'])==655750
 assert not any(plan['existing_same_day'].values()),'Existing same-day documents require review'
 t.plan=plan
 def save(k,x):c.put(ROOT+k,x)
 def rows(path,params=None):
  out=[];offset=0;size0=None
  while True:
   j=t.request(m.MS,path,params=dict(params or {},limit=1000,offset=offset));part=j['rows'];size=j['meta']['size']
   assert size0 is None or size==size0,'Pagination changed'
   size0=size;out+=part;offset+=len(part)
   if offset==size:return out
   assert part and offset<size and offset<50000
 def stocks():
  rs=rows('report/stock/all',{'filter':'store='+href(plan['store'])+';stockMode=all;quantityMode=all'})
  return {href(x):{'stock':x['stock'],'reserve':x['reserve']} for x in rs if href(x) in {href(z['product']) for z in plan['rows']}}
 def validate(kind,doc,positions,applied=None):
  for field in ('store','organization','agent'):assert href(doc[field])==href(plan[field]),field+' differs'
  assert doc['moment']==plan['moment']+'.000' or doc['moment']==plan['moment'],'Date differs'
  assert href(doc['rate']['currency'])==href(plan['currency']) and D(str(doc['rate'].get('value',1)))==1
  assert doc['externalCode']==plan['external_code']+'-'+kind
  assert D(str(doc['sum']))==655750,'Total differs'
  assert composition(positions)==composition(plan['positions']),'Product quantity/price differs'
  assert sum(D(str(x['quantity'])) for x in positions)==49
  if applied is not None:assert doc['applicable'] is applied
  if kind=='demand':assert href(doc['customerOrder'])==m.MS+'entity/customerorder/'+order['id']
  t.own.add('entity/'+kind+'/'+doc['id'])
 def ensure(kind,body):
  t.bodies[kind]=body
  found=rows('entity/'+kind,{'filter':'externalCode='+body['externalCode']});assert len(found)<=1,'Duplicate exact external code'
  if found:doc=t.request(m.MS,'entity/'+kind+'/'+found[0]['id'])
  else:
   assert not c.get(ROOT+'intent:'+kind),'Uncertain prior creation: no replay'
   assert c.claim(ROOT+'intent:'+kind,{'at':m.now(),'external_code':body['externalCode'],'plan_sha':digest(plan)})
   doc=t.request(m.MS,'entity/'+kind,'POST',body)
   save('create_response:'+kind,{'id':doc['id'],'name':doc['name'],'at':m.now()})
  positions=rows('entity/'+kind+'/'+doc['id']+'/positions');validate(kind,doc,positions)
  save('document:'+kind,{'id':doc['id'],'name':doc['name'],'applicable':doc['applicable'],'sum':doc['sum'],'at':m.now()})
  return doc
 try:
  snapshot=c.get(ROOT+'execution_snapshot')
  if snapshot:assert snapshot['plan_sha']==digest(plan),'Plan changed after execution began'
  else:
   before=stocks();short=[]
   for z in plan['rows']:
    s=before.get(href(z['product']),{'stock':0,'reserve':0})
    if s['stock']-s['reserve']<z['quantity']:short.append({'article':z['article'],'available':s['stock']-s['reserve'],'required':z['quantity']})
   assert not short,'Insufficient stock before execution'
   # Recheck duplicate documents immediately before the first business mutation.
   filt='store='+href(plan['store'])+';agent='+href(plan['agent'])+';moment>=2026-12-28 00:00:00;moment<=2026-12-28 23:59:59'
   assert not rows('entity/customerorder',{'filter':filt}) and not rows('entity/demand',{'filter':filt}),'Same-day document appeared'
   snapshot={'plan_sha':digest(plan),'stock_before':before,'at':m.now()};save('execution_snapshot',snapshot)
  base={k:plan[k] for k in ('store','organization','agent','moment','positions')}
  base.update(rate={'currency':plan['currency'],'value':1},vatEnabled=False,vatIncluded=True,
   description='Продажи ИП Смолюк на 28.12.2026 по файлу «'+plan['source_name']+'». 49 шт.; 78 690,00 RUB / 12 = 6 557,50 CNY. Цены в юанях; округление распределено до 0,01 CNY с сохранением точной общей суммы. Источник SHA256 '+plan['source_sha256'])
  order=ensure('customerorder',dict(base,name='281226 Смолюк реализация',externalCode=plan['external_code']+'-customerorder',applicable=True))
  assert order['applicable'] is True
  demand=ensure('demand',dict(base,externalCode=plan['external_code']+'-demand',applicable=False,customerOrder=m.meta(order)))
  if not demand['applicable']:
   assert c.claim(ROOT+'post_intent:demand',{'id':demand['id'],'at':m.now()}),'Prior posting must be reconciled'
   t.request(m.MS,'entity/demand/'+demand['id'],'PUT',{'applicable':True})
  demand=t.request(m.MS,'entity/demand/'+demand['id']);validate('demand',demand,rows('entity/demand/'+demand['id']+'/positions'),True)
  order=t.request(m.MS,'entity/customerorder/'+order['id']);validate('customerorder',order,rows('entity/customerorder/'+order['id']+'/positions'),True)
  expected={href(z['product']):D(str(snapshot['stock_before'][href(z['product'])]['stock']))-z['quantity'] for z in plan['rows']}
  for attempt in range(12):
   after=stocks();actual={h:D(str(after.get(h,{'stock':0})['stock'])) for h in expected}
   if actual==expected:break
   save('execution_status',{'status':'waiting_for_stock_report','at':m.now(),'attempt':attempt+1,'differences':[{'product':h,'expected':str(q),'actual':str(actual[h])} for h,q in expected.items() if q!=actual[h]]})
   if attempt==11:raise m.Stop('Stock report not reconciled; posted shipment not repeated')
   time.sleep(10)
  result={'status':'complete','at':m.now(),'warehouse':plan['store_name'],'warehouse_id':href(plan['store']).rsplit('/',1)[1],'organization':plan['organization_name'],'buyer':plan['agent_name'],'quantity':49,'sum_rub':78690,'sum_cny':6557.5,'currency':'CNY','rate_rub_per_cny':12,'products':len(plan['rows']),'document_positions':len(plan['positions']),'sku_quantities_and_prices_verified':True,'warehouse_stock_decreased_by':49,'stock_before':snapshot['stock_before'],'stock_after':after,'documents':{}}
  for kind,doc in [('customerorder',order),('demand',demand)]:
   result['documents'][kind]={'id':doc['id'],'name':doc['name'],'applicable':doc['applicable'],'sum_cny':doc['sum']/100,'url':'https://online.moysklad.ru/app/#'+kind+'/edit?id='+doc['id']}
  save('result',result);save('execution_status',{'status':'complete','at':m.now()});print('Buyer order and posted shipment verified; private receipt saved.')
 except Exception as e:
  save('execution_status',{'status':'blocked','at':m.now(),'error':str(e)});print('Execution stopped; inspect private receipt.');raise

if __name__=='__main__':main()
