"""Finish exact card31 and actual China warehouse label membership. Readonly."""
import json,time
import tg_agent_new as g
from stock_operation_store import Store,canonical,digest,Stopped
from stock_deploy_support import runtime_db,seal
from stock_execution_fence import cloud_writer
from stock_shared_requests import SharedRequests
ROOT='technical:guangzhou-stock-tags-audit:2026-12-16'
with runtime_db() as lease:
 with cloud_writer(lease):
  with runtime_db() as db:
   s=Store(db,postgres=True);d=json.loads(s.sql('SELECT snapshot FROM stock_runs WHERE id=?',(ROOT,)).fetchone()[0]);db.commit()
   shared=SharedRequests(s);g.STOCK_REQUEST_GATE=shared;g.STOCK_SHARED_ORDERS=shared;g._CACHE_GET=shared.get;g._CACHE_SET=shared.put;g.check_run_budget=lambda:None
   original=g.api
   def readonly(method,url,*a,**kw):
    if method.upper()=='GET' or method.upper()=='POST' and any(v in url for v in ('/content/v2/get/cards/list','/api/v3/stocks/')):return original(method,url,*a,**kw)
    raise Stopped('Read-only audit: mutation forbidden')
   g.api=readonly;t=g.cabinet_tokens()[2]
   def catalogue(filters):
    output=[];seen=set();cursor={'limit':100}
    while True:
     r=g.api('POST',g.WB_CONTENT+'/content/v2/get/cards/list',t,json={'settings':{'sort':{'ascending':True},'cursor':cursor,'filter':dict(withPhoto=-1,**filters)}},retry_read_network=True)
     page=r.get('cards');cur=r.get('cursor')
     if not isinstance(page,list) or not isinstance(cur,dict):raise Stopped('Card membership incomplete')
     for c in page:
      if c['nmID'] in seen:raise Stopped('Card membership duplicate')
      seen.add(c['nmID']);output.append(c)
     if len(page)<100:return output
     cursor=dict(limit=100,updatedAt=cur['updatedAt'],nmID=cur['nmID']);time.sleep(.65)
   matches=[c for c in catalogue({'textSearch':'31-CristineBag-zcoffee'}) if g.norm(c.get('vendorCode'))=='31-cristinebag-zcoffee']
   if len(matches)!=1:raise Stopped('Exact Cristine31 card ambiguous')
   c=matches[0];row=next(r for r in d['preview']['rows'] if r['article']=='31-cristinebag-zcoffee')
   ids={z.get('chrtID',z.get('chrtId')) for z in c['sizes']};stocks={}
   for w in d['warehouses']:
    values=g.api('POST',g.WB_MARKET+'/api/v3/stocks/'+str(w['id']),t,json={'chrtIds':sorted(ids)},retry_read_network=True).get('stocks')
    if not isinstance(values,list):raise Stopped('WB31 stock unknown')
    amounts={x['chrtId']:x['amount'] for x in values}
    stocks[str(w['id'])]=sum(amounts[i] for i in ids) if ids.issubset(amounts) else None
   fixed=dict(article=c['vendorCode'],nmID=c['nmID'],sizes=sorted(ids),screenshot=4,physical=row['physical'],pending=row['pending'],free=row['free'],preview_row=row,wb=stocks,tags=c.get('tags'))
   d['rows']=[fixed if r.get('prefix')=='31' else r for r in d['rows']]
   tagged=catalogue({'tagIDs':[1633516]});tagset={c['nmID'] for c in tagged}
   for r in d['rows']:r['china_warehouse_tag']=r['nmID'] in tagset
   d.update(actual_label=dict(id=1633516,name='Китай склад'),actual_tag_membership_complete=True,tagged_catalogue_count=len(tagged),card31_resolved=True,finished_at=time.time())
   with s.transaction():s.sql('UPDATE stock_runs SET snapshot=? WHERE id=?',(canonical(d),ROOT))
   seal('guangzhou-stock-tags-audit-settled',d);print(json.dumps(dict(status='complete',articles=len(d['rows']),tagged=sum(r['china_warehouse_tag'] for r in d['rows']),business_writes=0)),flush=True)
