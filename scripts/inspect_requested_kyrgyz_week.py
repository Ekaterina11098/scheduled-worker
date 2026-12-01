"""Read-only preparation of the owner's requested Kyrgyz weekly report."""
import collections,datetime,os,sys,traceback,urllib.request,xml.etree.ElementTree as ET
from decimal import Decimal,ROUND_FLOOR,ROUND_HALF_UP
sys.path.insert(0,'scripts')
import fbs_document_chain as m
ROOT=os.environ['REQUESTED_WEEKLY_ROOT'];assert ROOT=='weekly_report_review:ooo:20261123_20261129:'
class ReadOnly(m.Transport):
 def request(self,base,path,method='GET',body=None,params=None):
  if base==m.MS and method!='GET':raise m.Stop('This preparation cannot change accounting documents')
  if base==m.WB:raise m.Stop('Marketplace writes and unrelated requests prohibited')
  return super().request(base,path,method,body,params)
t=ReadOnly();db=m.Cache(t);w=m.Worker(t,db,{})
def norm(x):return m.href(x).split('?')[0]
def progress(stage):db.put(ROOT+'prepare_progress:v1',{'stage':stage,'at':m.now(),'run_id':os.environ.get('GITHUB_RUN_ID')})
def main():
 request=db.get(ROOT+'request:v1');assert request['writes_authorized'] and request['status'] not in ('cancelled','canceled','revoked')
 proof=db.get(ROOT+'source_proof:v1');assert proof and proof['rows']>0
 raw=[]
 for c in proof['chunks']:raw+=db.get(c['key'])
 assert len(raw)==proof['rows'] and len({str(x['rrdId']) for x in raw})==len(raw)
 assert {r['currency'] for r in raw}=={'KGS'} and all(r['dateFrom'][:10]==request['period_from'] and r['dateTo'][:10]==request['period_to'] for r in raw)
 progress('classifying_saved_source')
 groups=collections.defaultdict(lambda:{'s':[],'r':[]});operations=collections.Counter();quantity_issues=[]
 sorted_rows=sorted(enumerate(raw),key=lambda p:(Decimal(str(p[1].get('forPay') or 0)),p[0]))
 for i,r in sorted_rows:
  j=(r.get('docTypeName') or '').strip().casefold();k=(r.get('sellerOperName') or '').strip().casefold();operations[(j,k)]+=1
  typ='s' if j=='продажа' and k in ('продажа','добровольная компенсация при возврате') else 'r' if j=='возврат' and k=='возврат' else None
  if typ:
   if r['quantity']!=1:quantity_issues.append({'id':str(r['rrdId']),'quantity':r['quantity'],'article':r['vendorCode']})
   a=r['vendorCode'].strip().casefold();assert a;groups[a][typ].append(i)
 red=[];orange=[];sales={};returns={};selected=[]
 for a,g in groups.items():
  n=min(len(g['s']),len(g['r']));red+=g['s'][:n]+g['r'][:n]
  if len(g['s'])>n:sales[a]=len(g['s'])-n;selected+=g['s'][n:]
  if len(g['r'])>n:returns[a]=len(g['r'])-n;orange+=g['r'][n:]
 selected_set=set(selected);article_order=list(dict.fromkeys(r['vendorCode'].strip().casefold() for i,r in sorted_rows if i in selected_set))
 ids=sorted({str(r['reportId']) for r in raw})
 inp={'status':'source_complete' if proof.get('pagination_exhausted') else 'awaiting_completeness','source_complete':proof.get('pagination_exhausted') is True,'source_rows':len(raw),'report_ids':ids,'name':', '.join(ids),'comment':request['comment'],'filename':request['filename'],'sales':sales,'returns':returns,'sales_units':sum(sales.values()),'return_units':sum(returns.values()),'sales_articles':len(sales),'article_order':article_order,'red_pairs':len(red)//2,'quantity_issues':quantity_issues,'ids':{'red':[str(raw[i]['rrdId']) for i in red],'orange':[str(raw[i]['rrdId']) for i in orange],'unpaired_sales':[str(raw[i]['rrdId']) for i in selected]},'operations':[{'J':j,'K':k,'rows':n} for (j,k),n in operations.items()]}
 db.put(ROOT+'input:v1',inp);assert not quantity_issues
 progress('reading_live_currency_and_account_scope')
 previous=db.get('weekly_report_review:ooo:20261109_20261115:prepare:v1')
 out={'status':'reading','at':m.now(),'products':{},'stock':{},'basis':{},'return_costs':{},'duplicates':[],'missing_basis':[],'missing_costs':[],'source_complete':inp['source_complete']}
 for k in ('organization','agent','store'):
  out[k]=t.request(m.MS,norm(previous[k])[len(m.MS):]);assert out[k]['id']==previous[k]['id'] and not out[k].get('archived',False)
 assert out['store']['name']=='Киргизия WB FBO'
 currencies=w.ms_rows('entity/currency');out['currencies']=currencies
 previous_execution=db.get('weekly_report_review:ooo:20261109_20261115:execution:v1')
 prior_id=previous_execution['documents']['demand']['id'];prior=t.request(m.MS,'entity/demand/'+prior_id)
 out['live_previous_demand']={k:prior.get(k) for k in ('id','name','rate','moment','description','vatEnabled','vatIncluded')}
 out['currency']=t.request(m.MS,norm(prior['rate']['currency'])[len(m.MS):]);out['rate']=prior['rate']
 try:out['company_settings']=t.request(m.MS,'context/companysettings')
 except Exception as e:out['company_settings_error']=str(e)
 base=out.get('company_settings',{}).get('currency',{})
 assert base.get('isoCode')=='CNY' and base.get('default') is True and base.get('rate')==1,'Current base accounting CNY must be confirmed'
 out['legacy_document_rate_not_inherited']=out['rate']
 out['currency']=base;out['rate']={'currency':m.meta(base),'value':1}
 out['stock_cost_currency']='CNY';out['external_rub_per_cny']='12'
 out['accounting_currency_policy']='live default base CNY at value1; do not inherit nonsystem currency rate12'
 db.put(ROOT+'prepare:v1',out)
 flt=';'.join(k+'='+norm(out[k]) for k in ('organization','agent','store'))
 for typ in ('customerorder','demand','salesreturn'):
  for d in w.ms_rows('entity/'+typ,{'filter':flt+';moment>=2026-11-23 00:00:00'}):
   if any(i in d.get('name','')+' '+d.get('description','') for i in ids) or inp['comment'] in d.get('description',''):out['duplicates'].append({'type':typ,'id':d['id'],'name':d['name'],'description':d.get('description')})
 progress('reading_weekly_products_and_stock')
 wanted=list(dict.fromkeys(article_order+list(returns)))
 for a in wanted:
  ps=w.ms_rows('entity/product',{'filter':'article='+a+';archived=false'})
  assert len(ps)==1 and ps[0]['article'].strip().casefold()==a,'Product missing or ambiguous'
  out['products'][a]=ps[0]
 moment=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).strftime('%Y-%m-%d %H:%M:%S');out['moment']=moment
 bulk=w.ms_rows('report/stock/all',{'filter':'store='+norm(out['store'])+';moment='+moment+';stockMode=all;quantityMode=all'})
 byid={norm(r):r for r in bulk};assert len(byid)==len(bulk)
 current=t.request(m.MS,'report/stock/bystore/current',params={'stockType':'freeStock','include':'zeroLines'});assert isinstance(current,list)
 free={(x['storeId'],x['assortmentId']):x['freeStock'] for x in current}
 out['stock_exceptions']=[]
 for a,p in out['products'].items():
  ss=byid.get(norm(p),{});out['stock'][a]={k:ss.get(k) for k in ('stock','quantity','reserve','price','article')}
  if a in sales:
   q=sales[a];f=free.get((out['store']['id'],p['id']))
   if ss.get('stock',0)<q or ss.get('quantity',0)<q or (ss.get('price') or 0)<=0 or type(f) not in (int,float) or f<q:out['stock_exceptions'].append({'article':a,'needed':q,'stock':ss.get('stock',0),'available':ss.get('quantity',0),'free':f,'unit_cost_minor':ss.get('price')})
  if a in returns and (ss.get('price') or 0)>0:out['return_costs'][a]={'unit_minor':str(ss['price']),'source':'current FBO stock','at':m.now()}
 out['fresh_stock_at']=m.now();db.put(ROOT+'prepare:v1',out)
 progress('finding_return_bases')
 def positions(kind,uid):return w.ms_rows('entity/'+kind+'/'+uid+'/positions',{'expand':'assortment'})
 for d in w.ms_rows('entity/demand',{'filter':flt+';moment<='+moment,'order':'moment,desc'}):
  if set(out['basis'])==set(returns) and set(out['return_costs'])==set(returns):break
  if not d.get('applicable'):continue
  if any(i in d.get('name','')+' '+d.get('description','') for i in ids):continue
  ps=positions('demand',d['id']);cap=collections.Counter()
  for p in ps:
   a=(p['assortment'].get('article') or '').strip().casefold()
   if a in returns and a not in out['basis']:cap[a]+=p['quantity']
  if not cap:continue
  detail=t.request(m.MS,'entity/demand/'+d['id']);used=collections.Counter()
  for ref in detail.get('returns',[]):
   r=t.request(m.MS,norm(ref)[len(m.MS):])
   for p in positions('salesreturn',r['id']):used[(p['assortment'].get('article') or '').strip().casefold()]+=p['quantity']
  for a,q in cap.items():
   if q-used[a]>=returns[a]:out['basis'][a]={'id':d['id'],'name':d['name'],'moment':d['moment'],'capacity':q,'returned':used[a]}
  db.put(ROOT+'prepare:v1',out)
 out['missing_basis']=sorted(set(returns)-set(out['basis']));out['missing_costs']=sorted(set(returns)-set(out['return_costs']))
 today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).date();url='https://www.cbr.ru/scripts/XML_daily.asp?date_req='+today.strftime('%d/%m/%Y')
 with urllib.request.urlopen(url,timeout=45) as response:fxroot=ET.fromstring(response.read())
 val=next(v for v in fxroot.findall('Valute') if v.findtext('CharCode')=='KGS')
 out['fx']={'nominal':val.findtext('Nominal'),'rub':val.findtext('Value').replace(',','.'),'date':fxroot.attrib['Date'],'url':url};out['prepared_on']=today.isoformat()
 out['status']='prepared';out['completed_at']=m.now();db.put(ROOT+'prepare:v1',out);progress('prepared')
 print('Read-only weekly source classification and current accounting preflight retained privately.')
try:main()
except Exception as e:
 try:db.put(ROOT+'prepare_error:v1',{'at':m.now(),'error':str(e)[:1000],'trace':[{'line':x.lineno,'function':x.name} for x in traceback.extract_tb(e.__traceback__)],'run_id':os.environ.get('GITHUB_RUN_ID')})
 except Exception:pass
 print('Read-only weekly preparation stopped; private diagnostic saved.');raise SystemExit(1)
