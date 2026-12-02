"""Complete only the owner-authorized private weekly plan; retain all evidence privately."""
import sys,os,datetime,time,collections
from decimal import Decimal,ROUND_FLOOR
sys.path.insert(0,'scripts')
import fbs_document_chain as m
ROOT=os.environ['MANUAL_WEEKLY_ROOT'];MODE=os.environ.get('MANUAL_WEEKLY_PHASE','preflight')
assert ROOT.startswith('weekly_report_review:china:') and ROOT.endswith(':')
prefix='';allowed_updates=set()
class Scoped(m.Transport):
 def request(self,base,path,method='GET',body=None,params=None):
  if base==m.WB:raise m.Stop('Marketplace requests outside this Excel task')
  if base==m.MS and method!='GET':
   good=MODE=='execute' and ((method=='POST' and path in ('entity/customerorder','entity/demand','entity/salesreturn') and prefix and (body or {}).get('externalCode','').startswith(prefix)) or (method=='PUT' and path=='entity/salesreturn/new') or (method=='PUT' and path in allowed_updates and set(body or {})=={'description'}))
   if not good:raise m.Stop('Write outside authorized weekly documents')
  r=super().request(base,path,method,body,params)
  if base==m.MS and isinstance(r,dict):
   for d in r.get('rows',[]) if 'rows' in r else [r]:
    if prefix and d.get('externalCode')==prefix+'demand':allowed_updates.add('entity/demand/'+d['id'])
  return r
t=Scoped();db=m.Cache(t);w=m.Worker(t,db,{})
def progress(stage):db.put(ROOT+'manual_progress:v1',{'at':m.now(),'stage':stage,'phase':MODE,'run_id':os.environ.get('GITHUB_RUN_ID')})
def norm(x):return m.href(x).split('?')[0]
def rows(path,params=None):return w.ms_rows(path,params)
def doc(kind,uid):return t.request(m.MS,'entity/'+kind+'/'+uid)
def positions(kind,uid,stock=False):
 if not stock:return rows('entity/'+kind+'/'+uid+'/positions',{'expand':'assortment'})
 out=[];offset=0
 while True:
  data=t.request(m.MS,'entity/'+kind+'/'+uid+'/positions',params={'expand':'assortment','fields':'stock','limit':100,'offset':offset});page=data['rows'];out+=page;offset+=len(page)
  if offset==data['meta']['size']:return out
  assert page and offset<data['meta']['size']
def article(p):return (p['assortment'].get('article') or '').strip().casefold()
def counts(ps):
 c=collections.Counter()
 for p in ps:c[article(p)]+=p['quantity']
 return dict(c)
def assert_positions(ps,wanted,order):
 assert counts(ps)==wanted and len(ps)==len(wanted)
 assert [article(p) for p in ps]==order,'Position order differs from owner Excel'
 assert len({norm(p['assortment']) for p in ps})==len(ps),'Repeated products remain'
 assert all(p['price']==0 for p in ps)
def money(v):return format(v,',.2f').replace(',',' ').replace('.',',')
def main():
 global prefix
 progress('checking_owner_authorization')
 req=db.get(ROOT+'request:v1') or {};plan=db.get(ROOT+'manual_plan:v1') or {}
 assert req.get('writes_authorized') is True and req.get('status') not in ('cancelled','canceled','revoked','complete')
 assert req['manual_plan_key']==ROOT+'manual_plan:v1' and req['manual_sha256']==plan['sha256'] and plan['authorized'] is True
 assert req['merge_all_duplicate_articles'] and req['preserve_first_appearance_order']
 sales=plan['sales'];returns=plan['returns'];order=plan['article_order'];return_order=plan['return_order']
 assert len(sales)==len(order)==len(set(order)) and sum(sales.values())==plan['sales_units']==req['expected_sales_units']
 assert sum(returns.values())==plan['return_units']==req['expected_return_units']
 selected=collections.Counter()
 for p in plan['selected']:selected[p['article']]+=p['quantity']
 assert dict(selected)==sales and list(selected)==order and all(p['quantity']==1 for p in plan['selected']+plan['orange'])
 assert len({p['rrdId'] for p in plan['selected']+plan['orange']})==plan['sales_units']+plan['return_units']
 assert len(plan['report_ids'])==1;prefix='weekly-china-'+plan['report_ids'][0]+'-'
 previous=db.get(req['previous_scope_key']);assert previous
 prep={'status':'reading','at':m.now(),'source_sha256':plan['sha256'],'sales_units':sum(sales.values()),'unique_articles':len(order),'return_units':sum(returns.values()),'products':{},'stock_exceptions':[],'duplicates':[],'basis':{},'return_values':{},'article_order':order,'return_order':return_order}
 progress('reading_live_scope_and_base_currency')
 for k in ('organization','agent','store'):
  prep[k]=t.request(m.MS,norm(previous[k])[len(m.MS):]);assert prep[k]['id']==previous[k]['id'] and not prep[k].get('archived',False)
 assert prep['store']['name']=='Гонконг WB FBO'
 cur=t.request(m.MS,'context/companysettings')['currency']
 assert cur['isoCode']==req['base_currency']=='CNY' and cur['default'] is True and cur['rate']==1 and cur.get('system') is True
 prep['currency']=cur
 name=', '.join(plan['report_ids']);baseflt=';'.join(k+'='+norm(prep[k]) for k in ('organization','agent','store'))
 for kind in ('customerorder','demand','salesreturn'):
  for d in rows('entity/'+kind,{'filter':baseflt+';moment>='+plan['period_from']+' 00:00:00'}):
   if any(rid in d.get('name','')+' '+d.get('description','') for rid in plan['report_ids']) or plan['comment'] in d.get('description','') or d.get('externalCode','').startswith(prefix):prep['duplicates'].append({'type':kind,**{k:d.get(k) for k in ('id','name','externalCode','description')}})
 for d in rows('entity/customerorder',{'filter':'name='+name}):
  if not any(x['id']==d['id'] for x in prep['duplicates']):prep['duplicates'].append({'type':'customerorder',**{k:d.get(k) for k in ('id','name','externalCode','description')}})
 progress('matching_live_products')
 wanted=set(sales)|set(returns);found=collections.defaultdict(list)
 for p in rows('entity/product',{'filter':'archived=false'}):
  a=(p.get('article') or '').strip().casefold()
  if a in wanted:found[a].append(p)
 assert set(found)==wanted and all(len(v)==1 for v in found.values()),'Missing or ambiguous active products'
 prep['products']={a:found[a][0] for a in wanted};products=prep['products']
 moment=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).strftime('%Y-%m-%d %H:%M:%S');prep['moment']=moment
 progress('checking_actual_stock')
 bulk=rows('report/stock/all',{'filter':'store='+norm(prep['store'])+';moment='+moment+';stockMode=all;quantityMode=all'});byid={norm(r):r for r in bulk};assert len(byid)==len(bulk)
 current=t.request(m.MS,'report/stock/bystore/current',params={'stockType':'freeStock','include':'zeroLines'});assert isinstance(current,list)
 free={(x['storeId'],x['assortmentId']):x['freeStock'] for x in current};prep['stock']={}
 for a,q in sales.items():
  s=byid.get(norm(products[a]),{});f=free.get((prep['store']['id'],products[a]['id']))
  prep['stock'][a]={k:s.get(k) for k in ('stock','quantity','reserve','price')};prep['stock'][a]['free']=f
  if s.get('stock',0)<q or s.get('quantity',0)<q or (s.get('price') or 0)<=0 or not isinstance(f,(float,int)) or f<q:prep['stock_exceptions'].append({'article':a,'needed':q,**prep['stock'][a]})
 prep['fresh_stock_at']=m.now();db.put(ROOT+'manual_prepare:v1',prep)
 progress('finding_available_return_bases')
 demands=rows('entity/demand',{'filter':baseflt+';moment<='+moment,'order':'moment,desc'})
 for d0 in demands:
  if set(prep['basis'])==set(returns):break
  if not d0.get('applicable') or d0.get('externalCode')==prefix+'demand':continue
  ps=positions('demand',d0['id']);cap=collections.Counter(counts(ps));pending=(set(returns)-set(prep['basis']))&set(cap)
  if not pending:continue
  d=doc('demand',d0['id']);used=collections.Counter()
  for ref in d.get('returns',[]):
   r=t.request(m.MS,norm(ref)[len(m.MS):])
   if r.get('externalCode')==prefix+'return-'+d['id']:continue
   used.update(counts(positions('salesreturn',r['id'])))
  for a in pending:
   if cap[a]-used[a]>=returns[a]:prep['basis'][a]={'id':d['id'],'name':d['name'],'moment':d['moment'],'capacity':cap[a],'previously_returned':used[a]}
 for r in plan['orange']:
  ck=Decimal(str(r['CK']));assert ck>0 and ck==ck.quantize(Decimal('.01'))
  prep['return_values'][r['article']]={'unit_cny':str(ck),'source':'owner manually adjusted Excel CK','source_row':r['source_row']}
 prep['missing_basis']=sorted(set(returns)-set(prep['basis']));prep['status']='ready' if not prep['stock_exceptions'] and not prep['duplicates'] and not prep['missing_basis'] else 'blocked';prep['completed_at']=m.now();db.put(ROOT+'manual_prepare:v1',prep)
 if MODE=='preflight':progress('preflight_'+prep['status']);print('Private read-only preflight completed.');return
 assert MODE=='execute' and prep['status']=='ready','Preflight is blocked; no accounting write'
 assert db.claim(ROOT+'manual_execution_claim:v1',{'at':m.now(),'run_id':os.environ.get('GITHUB_RUN_ID'),'sha256':plan['sha256']}),'Execution already claimed; reconcile existing outcome'
 result={'status':'creating','started_at':m.now(),'source_sha256':plan['sha256'],'source_library_file_id':plan['library_file_id'],'documents':[],'pending_write':None,'sales_units':sum(sales.values()),'return_units':sum(returns.values()),'article_order':order,'currency':'CNY'}
 def save():db.put(ROOT+'documents:v1',result)
 save()
 common={k:m.meta(prep[k]) for k in ('organization','agent','store')};common.update(applicable=True,moment=moment,vatEnabled=True,vatIncluded=True,rate={'currency':m.meta(cur),'value':1})
 def scope(d):return all(norm(d.get(k,{}))==norm(prep[k]) for k in ('organization','agent','store')) and norm(d.get('rate',{}).get('currency',{}))==norm(cur) and Decimal(str(d['rate'].get('value',1)))==1
 states=[s for s in t.request(m.MS,'entity/customerorder/metadata').get('states',[]) if s['name']=='Доставлен'];assert len(states)==1
 def pos(a,q):return {'quantity':q,'price':0,'discount':0,'vat':0,'assortment':m.meta(products[a])}
 def ensure(kind,tag,body,wanted,sequence):
  ext=prefix+tag;found=rows('entity/'+kind,{'filter':'externalCode='+ext});assert len(found)<=1
  if found:d=found[0]
  else:
   assert not result.get('pending_write'),'Uncertain prior write requires reconciliation'
   assert db.claim(ROOT+'create_claim:'+tag,{'at':m.now(),'sha256':plan['sha256']}),'Document creation already claimed'
   result['pending_write']={'kind':kind,'externalCode':ext,'at':m.now()};save()
   try:d=t.request(m.MS,'entity/'+kind,'POST',{**body,'externalCode':ext})
   except Exception:
    result['status']='write_outcome_requires_reconciliation';save();raise
   result['pending_write']=None
  assert_positions(positions(kind,d['id']),wanted,sequence)
  assert scope(d) and d.get('applicable') is True and d['sum']==0
  e={'type':kind,'id':d['id'],'name':d['name']}
  if e not in result['documents']:result['documents'].append(e)
  save();return d
 progress('creating_merged_order')
 customerorder=ensure('customerorder','order',{**common,'name':name,'description':plan['comment'],'state':m.meta(states[0]),'positions':[pos(a,sales[a]) for a in order]},sales,order)
 # Revalidate stock immediately before writing the demand; an order reserves nothing.
 progress('rechecking_stock_before_shipment')
 latest=rows('report/stock/all',{'filter':'store='+norm(prep['store'])+';stockMode=all;quantityMode=all'});latest={norm(x):x for x in latest}
 for a,q in sales.items():
  s=latest.get(norm(products[a]),{});assert s.get('stock',0)>=q and s.get('quantity',0)>=q and (s.get('price') or 0)>0,'Stock changed before demand'
 demand=ensure('demand','demand',{**common,'description':plan['comment'],'customerOrder':m.meta(customerorder),'positions':[pos(a,sales[a]) for a in order]},sales,order)
 progress('valuing_posted_shipment')
 valuation=[]
 for attempt in range(3):
  valuation=[];bad=[]
  for p in positions('demand',demand['id'],True):
   q=Decimal(str(p['quantity']));cost=Decimal(str(p.get('stock',{}).get('cost') or 0));unit=(cost/q).to_integral_value(rounding=ROUND_FLOOR)
   if unit<=0:bad.append(article(p))
   valuation.append({'article':article(p),'quantity':str(q),'stock_cost_minor':str(cost),'unit_minor_floor':str(unit)})
  if not bad:break
  time.sleep(2)
 result['valuation_positions']=valuation;save();assert not bad,'Missing posted shipment valuation'
 total=sum(Decimal(p['unit_minor_floor'])*Decimal(p['quantity']) for p in valuation)/100
 ret=sum(Decimal(prep['return_values'][a]['unit_cny'])*q for a,q in returns.items())
 comment='Опт: '+money(total)+' юаней − рыжие возвраты '+money(ret)+' юаней = '+money(total-ret)+' юаней'
 t.request(m.MS,'entity/demand/'+demand['id'],'PUT',{'description':comment});result['wholesale_cny']=str(total);result['returns_cny']=str(ret);result['net_cny']=str(total-ret);result['demand_comment']=comment;save()
 groups={}
 for a in return_order:groups.setdefault(prep['basis'][a]['id'],{})[a]=returns[a]
 progress('posting_orange_returns')
 for ident,items in groups.items():
  basis=doc('demand',ident);assert basis.get('applicable') and all(norm(basis[k])==norm(prep[k]) for k in ('organization','agent','store'))
  template=t.request(m.MS,'entity/salesreturn/new','PUT',{'demand':m.meta(basis)});tps=template['positions']['rows'];assert len(tps)==template['positions'].get('meta',{}).get('size',len(tps))
  rps=[]
  for a,q in items.items():
   matches=[p for p in tps if norm(p['assortment'])==norm(products[a])];assert matches and sum(p['quantity'] for p in matches)>=q
   assert len({(p.get('vat',0),p.get('vatEnabled',template.get('vatEnabled',False))) for p in matches})==1,'Mixed VAT settings on repeated basis items'
   p=matches[0];rps.append({**pos(a,q),'vat':p.get('vat',0),'vatEnabled':p.get('vatEnabled',template.get('vatEnabled',False))})
  ensure('salesreturn','return-'+ident,{**common,'vatEnabled':template.get('vatEnabled',False),'vatIncluded':template.get('vatIncluded',True),'description':'рыжие возвраты из '+plan['comment'],'demand':m.meta(basis),'positions':rps},items,list(items))
 progress('verifying_all_live_documents')
 checks=[];returned=collections.Counter()
 for e in result['documents']:
  k=e['type'];d=doc(k,e['id']);ps=positions(k,d['id']);items=counts(ps)
  assert scope(d) and d.get('applicable') is True and d['sum']==0 and all(p['price']==0 for p in ps)
  assert len(rows('entity/'+k,{'filter':'externalCode='+d['externalCode']}))==1
  if k=='customerorder':
   assert_positions(ps,sales,order);assert norm(d.get('state',{}))==norm(states[0]) and d.get('description')==plan['comment'] and [norm(x) for x in d.get('demands',[])]==[norm(demand)]
  elif k=='demand':assert_positions(ps,sales,order);assert norm(d['customerOrder'])==norm(customerorder) and d['description']==comment
  else:
   ident=norm(d['demand']).split('/')[-1];assert_positions(ps,groups[ident],list(groups[ident]));assert d['description']=='рыжие возвраты из '+plan['comment'];returned.update(items)
  checks.append({**e,'quantity':sum(items.values()),'positions':len(ps),'all_prices_zero':True,'posted':True,'order_verified':True,'duplicates_merged':True,'comment':d['description'],'basis_id':norm(d.get('demand',{})).split('/')[-1] if k=='salesreturn' else None})
 assert dict(returned)==returns and len(checks)==2+len(groups) and len(rows('entity/customerorder',{'filter':'name='+name}))==1
 result.update(status='complete',completed_at=m.now(),checks=checks,all_prices_zero=True,all_posted=True,duplicate_check=True,all_articles_merged=True,first_appearance_order_verified=True,unique_articles=len(order));save()
 db.put(ROOT+'execution:v1',{'status':'complete','documents_created':True,'completed_at':result['completed_at'],'documents':result['documents'],'source_sha256':plan['sha256'],'sales_units':sum(sales.values()),'return_units':sum(returns.values()),'unique_articles':len(order),'merged':True,'order_verified':True})
 req.update(status='complete',completed_at=result['completed_at']);db.put(ROOT+'request:v1',req);progress('complete');print('Authorized weekly documents completed and verified privately.')
try:main()
except Exception as e:
 db.put(ROOT+'manual_error:v1',{'at':m.now(),'phase':MODE,'type':type(e).__name__,'error':str(e),'run_id':os.environ.get('GITHUB_RUN_ID')});raise
