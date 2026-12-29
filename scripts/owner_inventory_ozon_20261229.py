"""Apply one fully specified inventory and its linked warehouse adjustments."""
import collections
import datetime as dt
import decimal
import hashlib
import json
import os
import sys
import time
import traceback

sys.path.insert(0, 'scripts')
import fbs_document_chain as m

ROOT = os.environ['INVENTORY_TASK_ROOT']
assert ROOT == 'inventory:ozon:20261229:b6eadbabd476:'
D = decimal.Decimal

def href(obj):
    return m.href(obj).split('?')[0]

def meta(obj):
    return {'meta': {'href': href(obj), 'type': obj['meta']['type'], 'mediaType': 'application/json'}}

class Restricted(m.Transport):
    def __init__(self):
        super().__init__()
        self.plan = None
        self.own = set()
        self.inventory_id = None

    def request(self, base, path, method='GET', body=None, params=None):
        if base == m.WB:
            raise m.Stop('WB is outside this inventory')
        if base == m.MS and method != 'GET':
            assert self.plan is not None, 'No validated inventory plan'
            parts = path.split('/')
            if method == 'POST' and len(parts) == 2 and parts[0] == 'entity' and parts[1] in ('inventory','enter','loss'):
                assert href(body['store']) == href(self.plan['store'])
                assert href(body['organization']) == href(self.plan['organization'])
                assert body['externalCode'].startswith(self.plan['external_code'])
                if parts[1] != 'inventory':
                    assert body['inventory']['meta']['href'] == m.MS+'entity/inventory/'+self.inventory_id
                    assert href(body['rate']['currency']) == href(self.plan['currency']) and body['rate']['value'] == 1
                    assert body['applicable'] is False
            elif method == 'PUT' and len(parts) == 3 and parts[:2] in (['entity','enter'],['entity','loss']) and parts[2] == 'new':
                assert self.inventory_id and body == {'inventory': {'meta': {'href':m.MS+'entity/inventory/'+self.inventory_id,'type':'inventory','mediaType':'application/json'}}}
            elif method == 'PUT' and len(parts) == 3 and parts[1] in ('enter','loss') and (parts[1],parts[2]) in self.own:
                assert body == {'applicable':True}
            else:
                raise m.Stop('Mutation outside the requested inventory')
        return super().request(base,path,method,body,params)

t = Restricted()
db = m.Cache(t)
w = m.Worker(t,db,{})

def save(suffix, obj):
    db.put(ROOT+suffix,obj)

def stock():
    rs = w.ms_rows('report/stock/all',{'filter':'store='+href(t.plan['store'])})
    return {href(r):D(str(r['stock'])) for r in rs if D(str(r.get('stock',0))) != 0}

def wait_stock(expected, stage):
    for attempt in range(12):
        actual=stock()
        if actual==expected:
            return actual
        differences=[{'product':k,'expected':float(expected.get(k,0)),'actual':float(actual.get(k,0))}
                     for k in set(expected)|set(actual) if expected.get(k,0)!=actual.get(k,0)]
        save('execution_status:v1',{'status':'waiting_for_stock_report','stage':stage,'attempt':attempt+1,
             'at':m.now(),'expected_units':float(sum(expected.values())),
             'actual_units':float(sum(actual.values())),'differences':differences})
        if attempt<11:
            time.sleep(10)
    raise m.Stop('Stock report has not reconciled; no posting repeated')

def read_document(kind, doc_id):
    doc = t.request(m.MS,'entity/'+kind+'/'+doc_id)
    rows = w.ms_rows('entity/'+kind+'/'+doc_id+'/positions')
    return doc,rows

def expected_positions(kind):
    out = {}
    for r in t.plan['rows']:
        diff = D(str(r['difference']))
        if kind == 'inventory':
            out[href(r['product'])] = (D(str(r['fact'])),D(str(r['price_minor'])),D(str(r['book'])))
        elif kind == 'enter' and diff > 0:
            out[href(r['product'])] = (diff,D(str(r['price_minor'])))
        elif kind == 'loss' and diff < 0:
            out[href(r['product'])] = (-diff,D(str(r['price_minor'])))
    return out

def validate_document(kind, doc, rows, expected_applied=None):
    assert href(doc['store']) == href(t.plan['store']) and href(doc['organization']) == href(t.plan['organization'])
    target=expected_positions(kind)
    actual={}
    for r in rows:
        k=href(r['assortment'])
        assert k not in actual,'Duplicate document product'
        actual[k]=(D(str(r['quantity'])),D(str(r['price'])))
        if kind=='inventory':
            actual[k] += (D(str(r['calculatedQuantity'])),)
            assert D(str(r['correctionAmount'])) == actual[k][0]-actual[k][2]
    assert actual == target,'Document composition or unit costs differ from source plan'
    assert D(str(doc['sum'])) == sum(qp[0]*qp[1] for qp in target.values()),'Document total differs from source plan'
    if kind!='inventory':
        assert href(doc['inventory']) == m.MS+'entity/inventory/'+t.inventory_id
        assert href(doc['rate']['currency']) == href(t.plan['currency'])
        assert D(str(doc['rate'].get('value',1))) == 1
        if expected_applied is not None:
            assert doc['applicable'] is expected_applied
        t.own.add((kind,doc['id']))

def find(kind, code):
    rows=w.ms_rows('entity/'+kind,{'filter':'externalCode='+code})
    assert len(rows)<=1,'Duplicate operation external code'
    return rows[0] if rows else None

def ensure(kind, body):
    code=body['externalCode']
    found=find(kind,code)
    intent=ROOT+'create_intent:'+kind+':v1'
    if not found:
        if db.get(intent):
            raise m.Stop('Uncertain previous creation; no second POST')
        assert db.claim(intent,{'at':m.now(),'external_code':code,'source_hash':t.plan['source_hash']}),'Creation already claimed'
        try:
            found=t.request(m.MS,'entity/'+kind,'POST',body)
            save('create_response:'+kind+':v1',{'at':m.now(),'id':found.get('id'),'received':True})
        except Exception as e:
            save('create_response:'+kind+':v1',{'at':m.now(),'uncertain':True,'error':str(e)})
            for attempt in range(5):
                found=find(kind,code)
                if found:break
                if attempt<4:time.sleep(3)
            if not found:raise m.Stop('Creation outcome not reconciled; POST not repeated')
    doc,rows=read_document(kind,found['id'])
    if kind=='inventory':t.inventory_id=doc['id']
    validate_document(kind,doc,rows)
    save('document:'+kind+':v1',{'at':m.now(),'document':doc,'positions':rows})
    return doc,rows

def apply(kind, doc):
    current,rows=read_document(kind,doc['id'])
    validate_document(kind,current,rows)
    if not current['applicable']:
        key=ROOT+'apply_intent:'+kind+':v1'
        if db.get(key):raise m.Stop('Prior uncertain application; no blind PUT replay')
        assert db.claim(key,{'at':m.now(),'id':doc['id']}),'Application already claimed'
        try:
            t.request(m.MS,'entity/'+kind+'/'+doc['id'],'PUT',{'applicable':True})
        except Exception as e:
            save('apply_response:'+kind+':v1',{'at':m.now(),'uncertain':True,'error':str(e)})
    after,rows=read_document(kind,doc['id'])
    validate_document(kind,after,rows,expected_applied=True)
    save('document:'+kind+':v1',{'at':m.now(),'document':after,'positions':rows})
    return after

def main():
    previous=db.get(ROOT+'result:v1')
    if previous and previous.get('status')=='complete':
        print('Requested inventory already verified; no operation repeated.')
        return
    cfg=db.get(ROOT+'input:v1')
    plan=db.get(ROOT+'plan:v1')
    assert cfg['authorized'] and cfg['scope']=='full_warehouse_inventory_and_linked_adjustments'
    assert plan['status']=='ready' and not plan['missing_costs'] and not plan['exceptions']
    assert plan['source_hash']==cfg['source_hash']
    assert plan['summary']['fact_units']==cfg['expected_total']
    assert all(r['price_minor'] is not None and r['price_minor']>=0 for r in plan['rows'])
    assert len({href(r['product']) for r in plan['rows']})==len(plan['rows'])
    t.plan=plan
    currencies=w.ms_rows('entity/currency')
    base=[c for c in currencies if c.get('default')]
    assert len(base)==1 and base[0]['isoCode']=='CNY' and href(base[0])==href(plan['currency']) and D(str(base[0]['rate']))==1
    wh=t.request(m.MS,'entity/store/'+cfg['warehouse_id'])
    org=t.request(m.MS,'entity/organization/'+cfg['organization_id'])
    preflight=db.get(ROOT+'preflight:v1')
    assert wh['name']==cfg['warehouse_name'] and org['id']==cfg['organization_id'] and org['name']==preflight['organization']['name']
    book={href(r['product']):D(str(r['book'])) for r in plan['rows'] if D(str(r['book']))!=0}
    fingerprint=hashlib.sha256(json.dumps(plan['rows'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    snapshot=db.get(ROOT+'execution_snapshot:v1')
    if snapshot:
        assert snapshot['plan_hash']==fingerprint,'Plan changed after inventory execution began'
    else:
        assert stock()==book,'Warehouse quantities changed after preparation'
        save('execution_snapshot:v1',{'at':m.now(),'plan_hash':fingerprint,'plan':plan,'currency_before':currencies})
    save('execution_status:v1',{'status':'creating_inventory','at':m.now(),'summary':plan['summary']})
    moment=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime('%Y-%m-%d %H:%M:%S')
    desc=f"Инвентаризация по данным владельца от {cfg['date']}. Факт: столбец «Всего, включая Ищем» таблицы Ozon_FBO_FBS_остатки_29-12-2026 бот, {cfg['expected_total']} шт. Себестоимость в юанях из выгрузки Озон МС-2026 12 29; для отсутствующих позиций — с основного склада МСК по подтверждению владельца. Отсутствующие в факте товары учтены с фактом 0."
    body={'organization':plan['organization'],'store':plan['store'],'moment':moment,'externalCode':plan['external_code'],'description':desc,'positions':[]}
    for r in plan['rows']:
        body['positions'].append({'assortment':r['product'],'quantity':r['fact'],'calculatedQuantity':r['book'],'price':r['price_minor']})
    inventory,invrows=ensure('inventory',body)
    staged={}
    for kind in ('enter','loss'):
        wanted=expected_positions(kind)
        if not wanted:continue
        template=t.request(m.MS,'entity/'+kind+'/new','PUT',{'inventory':meta(inventory)})
        # Use the API-generated relationship and numbering, while keeping the agreed costs.
        child={k:template[k] for k in ('name','expenseItem') if template.get(k) is not None}
        child.update(organization=plan['organization'],store=plan['store'],inventory=meta(inventory),moment=inventory['moment'],externalCode=plan['external_code']+'-'+kind,description=f"По инвентаризации {inventory['name']} от {cfg['date']}. Факт {cfg['expected_total']} шт. Стоимость в CNY.",rate={'currency':plan['currency'],'value':1},applicable=False,positions=[])
        for r in plan['rows']:
            ph=href(r['product'])
            if ph in wanted:
                child['positions'].append({'assortment':r['product'],'quantity':float(wanted[ph][0]),'price':r['price_minor']})
        doc,rs=ensure(kind,child)
        staged[kind]=doc
    expected=dict(book)
    for kind,doc in staged.items():
        if doc['applicable']:
            for ph,(q,price) in expected_positions(kind).items():
                expected[ph]=expected.get(ph,D(0))+(q if kind=='enter' else -q)
                if expected[ph]==0:del expected[ph]
    wait_stock(expected,'before_posting')
    posted={}
    for kind in ('enter','loss'):
        if kind not in staged:continue
        save('execution_status:v1',{'status':'posting_'+kind,'at':m.now(),'inventory_id':inventory['id']})
        was_applied=staged[kind]['applicable']
        posted[kind]=apply(kind,staged[kind])
        if not was_applied:
            for ph,(q,price) in expected_positions(kind).items():
                expected[ph]=expected.get(ph,D(0))+(q if kind=='enter' else -q)
                if expected[ph]==0:del expected[ph]
        wait_stock(expected,'after_'+kind)
    final_inventory,rs=read_document('inventory',inventory['id'])
    validate_document('inventory',final_inventory,rs)
    for kind,doc in posted.items():
        refs=final_inventory.get('enters' if kind=='enter' else 'losses',[])
        assert href(doc) in {href(x) for x in refs},'Missing inventory relationship'
    desired={href(r['product']):D(str(r['fact'])) for r in plan['rows'] if D(str(r['fact']))!=0}
    actual=wait_stock(desired,'final')
    assert actual==desired and sum(actual.values())==cfg['expected_total']
    currencies_after=w.ms_rows('entity/currency')
    assert currencies_after==currencies,'Currency settings changed'
    def brief(kind,doc):
        return {'id':doc['id'],'name':doc['name'],'url':'https://online.moysklad.ru/app/#'+kind+'/edit?id='+doc['id'],'sum_cny':doc['sum']/100,'applicable':doc.get('applicable')}
    result={'status':'complete','at':m.now(),'inventory':brief('inventory',final_inventory),'adjustments':{k:brief(k,v) for k,v in posted.items()},'summary':plan['summary'],'stock_after_units':float(sum(actual.values())),'stock_after_positions':len(actual),'all_sku_quantities_verified':True,'currency_iso':'CNY','currency_settings_unchanged':True,'warehouse_id':cfg['warehouse_id'],'organization_id':cfg['organization_id'],'source_hash':cfg['source_hash']}
    save('stock_after:v1',{'at':m.now(),'quantities':{k:float(v) for k,v in actual.items()}})
    save('result:v1',result)
    save('execution_status:v1',{'status':'complete','at':m.now(),'stock_after_units':cfg['expected_total'],'inventory_id':inventory['id']})
    print('Requested inventory and linked adjustments verified; final warehouse quantities match the supplied facts.')

if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        try:save('execution_status:v1',{'status':'stopped','at':m.now(),'error':str(exc),'type':type(exc).__name__,'trace':traceback.format_exc()})
        except Exception:pass
        print('Requested inventory stopped; inspect private evidence before any replay.')
        sys.exit(1)
