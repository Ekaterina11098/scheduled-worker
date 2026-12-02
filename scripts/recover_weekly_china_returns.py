"""Resume only rejected weekly returns after live absence reconciliation."""
import sys,os,json,gzip,urllib.request,urllib.error,datetime,collections
from decimal import Decimal
sys.path.insert(0,'scripts')
import fbs_document_chain as m
ROOT=os.environ['MANUAL_WEEKLY_ROOT'];assert ROOT.startswith('weekly_report_review:china:') and ROOT.endswith(':')
class Scoped(m.Transport):
 def request(self,base,path,method='GET',body=None,params=None):
  if base==m.WB or (base==m.MS and method!='GET' and not(method=='PUT' and path=='entity/salesreturn/new')):raise m.Stop('Recovery cannot alter existing accounting documents')
  return super().request(base,path,method,body,params)
t=Scoped();db=m.Cache(t);w=m.Worker(t,db,{})
def norm(x):return m.href(x).split('?')[0]
def rows(path,params=None):return w.ms_rows(path,params)
def doc(kind,uid):return t.request(m.MS,'entity/'+kind+'/'+uid)
def positions(kind,uid):return rows('entity/'+kind+'/'+uid+'/positions',{'expand':'assortment'})
def article(p):return (p['assortment'].get('article') or '').strip().casefold()
def checkpos(ps,wanted,sequence):
 assert len(ps)==len(wanted) and [article(p) for p in ps]==sequence
 assert {article(p):p['quantity'] for p in ps}==wanted
 assert len({norm(p['assortment']) for p in ps})==len(ps) and all(p['price']==0 for p in ps)
def progress(stage):db.put(ROOT+'manual_returns_progress:v1',{'at':m.now(),'stage':stage,'run_id':os.environ.get('GITHUB_RUN_ID')})
def post_return(body):
 assert body['externalCode'].startswith(prefix+'return-') and body['applicable'] and all(p['price']==0 for p in body['positions'])
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kwargs):raise m.Stop('Redirect refused')
 headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept':'application/json;charset=utf-8','Content-Type':'application/json','Accept-Encoding':'gzip'}
 request=urllib.request.Request(m.MS+'entity/salesreturn',data=json.dumps(body,ensure_ascii=False).encode(),headers=headers,method='POST')
 try:
  with urllib.request.build_opener(NoRedirect).open(request,timeout=60) as response:
   raw=response.read()
   if response.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
   return json.loads(raw)
 except urllib.error.HTTPError as e:
  raw=e.read()
  if e.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
  try:detail=json.loads(raw)
  except Exception:detail={'unparsed_response':True}
  db.put(ROOT+'return_api_error:v1',{'at':m.now(),'http':e.code,'detail':detail,'externalCode':body['externalCode']})
  raise m.Stop('Return API rejected request: HTTP_'+str(e.code)) from None
def main():
 global prefix
 progress('reconciling_rejected_return')
 req=db.get(ROOT+'request:v1');plan=db.get(ROOT+'manual_plan:v1');prep=db.get(ROOT+'manual_prepare:v1');result=db.get(ROOT+'documents:v1');diagnosis=db.get(ROOT+'return_diagnosis:v1');error=db.get(ROOT+'manual_error:v1')
 assert req['writes_authorized'] and req['status']!='complete' and req['manual_sha256']==plan['sha256']==result['source_sha256']
 assert result['status']=='write_outcome_requires_reconciliation' and error['error']=='HTTP_412 POST entity/salesreturn'
 assert diagnosis['status']=='diagnosed' and not diagnosis['returns_found']
 prefix='weekly-china-'+plan['report_ids'][0]+'-';sales=plan['sales'];sequence=plan['article_order'];wantedreturns=plan['returns']
 basecur=t.request(m.MS,'context/companysettings')['currency'];assert basecur['isoCode']=='CNY' and basecur['default'] and basecur['rate']==1
 common={k:m.meta(prep[k]) for k in ('organization','agent','store')}
 def scope(d):return all(norm(d[k])==norm(prep[k]) for k in ('organization','agent','store'))
 saved={e['type']:e for e in result['documents']};assert set(saved)=={'customerorder','demand'}
 order=doc('customerorder',saved['customerorder']['id']);demand=doc('demand',saved['demand']['id'])
 for kind,d in [('customerorder',order),('demand',demand)]:
  checkpos(positions(kind,d['id']),sales,sequence);assert scope(d) and d['applicable'] and d['sum']==0 and norm(d['rate']['currency'])==norm(basecur) and Decimal(str(d['rate'].get('value',1)))==1
 assert norm(demand['customerOrder'])==norm(order) and [norm(x) for x in order['demands']]==[norm(demand)]
 groups={}
 for a in plan['return_order']:groups.setdefault(prep['basis'][a]['id'],{})[a]=wantedreturns[a]
 returned=collections.Counter();rchecks=[]
 for uid,items in groups.items():
  progress('checking_basis_'+uid)
  basis=doc('demand',uid);assert scope(basis) and basis['applicable']
  ext=prefix+'return-'+uid;found=rows('entity/salesreturn',{'filter':'externalCode='+ext});assert len(found)<=1
  if found:d=found[0]
  else:
   # A 412 rejected the first POST; a fresh query confirms no created return.
   assert db.claim(ROOT+'return_recovery_claim:'+uid,{'at':m.now(),'source_sha256':plan['sha256'],'confirmed_absent':True,'previous_http':412 if (result.get('pending_write') or {}).get('externalCode')==ext else None})
   ps=positions('demand',uid);cap=collections.Counter()
   for p in ps:cap[article(p)]+=p['quantity']
   used=collections.Counter()
   for ref in basis.get('returns',[]):
    old=t.request(m.MS,norm(ref)[len(m.MS):])
    for p in positions('salesreturn',old['id']):used[article(p)]+=p['quantity']
   for a,q in items.items():assert cap[a]-used[a]>=q
   template=t.request(m.MS,'entity/salesreturn/new','PUT',{'demand':m.meta(basis)});rate=template['rate']
   currency=t.request(m.MS,norm(rate['currency'])[len(m.MS):]);assert currency['isoCode']=='CNY'
   assert rate==basis['rate'],'Template must preserve the basis currency settings'
   tps=template['positions']['rows'];assert len(tps)==template['positions'].get('meta',{}).get('size',len(tps));rps=[]
   for a,q in items.items():
    matches=[p for p in tps if norm(p['assortment'])==norm(prep['products'][a])]
    assert matches and sum(p['quantity'] for p in matches)>=q
    assert len({(p.get('vat',0),p.get('vatEnabled',template.get('vatEnabled',False))) for p in matches})==1
    p=matches[0];rps.append({'assortment':m.meta(prep['products'][a]),'quantity':q,'price':0,'discount':0,'vat':p.get('vat',0),'vatEnabled':p.get('vatEnabled',template.get('vatEnabled',False))})
   body={**common,'moment':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).strftime('%Y-%m-%d %H:%M:%S'),'applicable':True,'rate':rate,'vatEnabled':template.get('vatEnabled',False),'vatIncluded':template.get('vatIncluded',True),'demand':m.meta(basis),'description':'рыжие возвраты из '+plan['comment'],'externalCode':ext,'positions':rps}
   result['pending_write']={'kind':'salesreturn','externalCode':ext,'at':m.now()};result['status']='recovering_returns';db.put(ROOT+'documents:v1',result)
   d=post_return(body)
  checkpos(positions('salesreturn',d['id']),items,list(items));assert scope(d) and d['applicable'] and d['sum']==0 and norm(d['demand'])==norm(basis)
  assert d['rate']==basis['rate'] and d['description']=='рыжие возвраты из '+plan['comment']
  assert len(rows('entity/salesreturn',{'filter':'externalCode='+ext}))==1
  e={'type':'salesreturn','id':d['id'],'name':d['name']};result['documents'].append(e);result['pending_write']=None;db.put(ROOT+'documents:v1',result)
  returned.update(items);rchecks.append({**e,'quantity':sum(items.values()),'positions':len(items),'basis_id':uid,'basis_name':basis['name'],'posted':True,'all_prices_zero':True,'order_verified':True,'duplicates_merged':True,'inherited_basis_currency':True,'rate':d['rate'],'items':items})
 assert dict(returned)==wantedreturns
 progress('final_live_verification')
 checks=[]
 for kind,saved_doc in [('customerorder',order),('demand',demand)]:
  d=doc(kind,saved_doc['id']);ps=positions(kind,d['id']);checkpos(ps,sales,sequence);assert scope(d) and d['applicable'] and d['sum']==0
  assert len(rows('entity/'+kind,{'filter':'externalCode='+d['externalCode']}))==1
  if kind=='customerorder':
   assert d['description']==plan['comment'] and [norm(x) for x in d['demands']]==[norm(demand)]
   states=t.request(m.MS,'entity/customerorder/metadata')['states'];assert any(s['name']=='Доставлен' and norm(s)==norm(d['state']) for s in states)
  else:assert d['description']==result['demand_comment'] and norm(d['customerOrder'])==norm(order)
  checks.append({'type':kind,'id':d['id'],'name':d['name'],'quantity':sum(sales.values()),'positions':len(ps),'all_prices_zero':True,'posted':True,'order_verified':True,'duplicates_merged':True,'comment':d['description']})
 for e in rchecks:
  d=doc('salesreturn',e['id']);ps=positions('salesreturn',e['id']);checkpos(ps,e['items'],list(e['items']));assert d['applicable'] and d['sum']==0 and scope(d)
 checks+=rchecks
 assert len(rows('entity/customerorder',{'filter':'name='+', '.join(plan['report_ids'])}))==1
 result.update(status='complete',completed_at=m.now(),checks=checks,all_prices_zero=True,all_posted=True,duplicate_check=True,all_articles_merged=True,first_appearance_order_verified=True,unique_articles=len(sequence),return_currency_policy='Inherited CNY currency and rate of each demand template; existing demands unchanged',error_recovered=True)
 db.put(ROOT+'documents:v1',result)
 db.put(ROOT+'execution:v1',{'status':'complete','documents_created':True,'completed_at':result['completed_at'],'documents':result['documents'],'source_sha256':plan['sha256'],'sales_units':sum(sales.values()),'return_units':sum(returned.values()),'unique_articles':len(sequence),'merged':True,'order_verified':True})
 req.update(status='complete',completed_at=result['completed_at']);db.put(ROOT+'request:v1',req)
 error.update(resolved=True,resolved_at=result['completed_at'],resolution='Return template currency inherited after absence reconciliation');db.put(ROOT+'manual_error:v1',error)
 db.put(ROOT+'manual_progress:v1',{'at':m.now(),'phase':'execute','stage':'complete','run_id':os.environ.get('GITHUB_RUN_ID')});progress('complete');print('Weekly shipment and three returns completed and verified privately.')
try:main()
except Exception as e:
 db.put(ROOT+'manual_returns_error:v1',{'at':m.now(),'type':type(e).__name__,'error':str(e),'run_id':os.environ.get('GITHUB_RUN_ID')});raise
