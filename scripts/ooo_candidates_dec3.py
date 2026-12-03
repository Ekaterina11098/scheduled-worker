"""Exact two-SKU cost audit. MoySklad GET and one WB tariff GET; no provider writes."""
import os,json,re,time,base64,hashlib,datetime,requests
from china_codex_cloud import DB,stamp
from moysklad_warehouses import select_store
ROOT='ooo_agent:cost_candidates:2026-12-03:v1';BASE='https://api.moysklad.ru/api/remap/1.2'
def main():
 db=DB();auth=db.get(ROOT+':request')or{}
 if auth.get('status')!='approved_read_only'or auth.get('cabinet')!='token_1'or len(auth.get('products',[]))!=3:raise PermissionError('Exact three-product read authorization required')
 old=db.get(ROOT+':evidence')or{}
 if old.get('status')=='complete':print('Complete evidence retained; no duplicate reads');return
 state=old or{'status':'reading','started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'products':[],'documents':[],'wb_writes':0,'moysklad_writes':0,'telegram_calls':0,'model_calls':0}
 def save():db.update(ROOT+':evidence',state)if db.get(ROOT+':evidence')else db.once(ROOT+':evidence',state)
 save();token=os.environ['MOYSKLAD_API_TOKEN'];cache={}
 def get(path,params=None):
  if not(path in('/entity/product','/entity/currency','/entity/store','/report/stock/all','/entity/supply','/entity/enter')or re.fullmatch(r'/entity/(supply|enter)/[0-9a-f-]{36}/positions',path)):raise PermissionError('MoySklad read scope')
  key=path+json.dumps(params or{},sort_keys=True)
  if key in cache:return cache[key]
  for n in range(3):
   r=requests.get(BASE+path,params=params,headers={'Authorization':'Bearer '+token,'Accept-Encoding':'gzip','Accept':'application/json;charset=utf-8'},timeout=(10,45),allow_redirects=False)
   if r.status_code==429 or 500<=r.status_code<=599:
    if n==2:raise RuntimeError('MoySklad read HTTP '+str(r.status_code))
    time.sleep(max(2,float(r.headers.get('Retry-After')or 2)));continue
   if r.status_code!=200:raise RuntimeError('MoySklad read HTTP '+str(r.status_code)+' '+path)
   value=r.json()
   if value.get('errors'):raise RuntimeError('MoySklad returned read error')
   cache[key]=value;return value
 def pages(path,params=None):
  rows=[];offset=0
  while True:
   value=get(path,dict(params or{},limit=1000,offset=offset));part=value['rows'];rows+=part;offset+=len(part)
   size=value['meta']['size']
   if offset==size:return rows
   if not part or offset>5000:raise RuntimeError('Bounded page completeness failed')
 currencies=pages('/entity/currency');state['currencies']=[{k:c.get(k)for k in('id','name','isoCode','code','rate','default','multiplicity','indirect')}for c in currencies]
 curmap={c['meta']['href']:c for c in currencies};store=select_store(pages('/entity/store'),'msk');state['store']={k:store.get(k)for k in('id','name','meta')}
 products=[]
 for wanted in auth['products']:
  ps=pages('/entity/product',{'filter':'article='+wanted['article']})
  ps=[p for p in ps if p.get('article')==wanted['article']]
  if len(ps)!=1:raise RuntimeError('Exact product identity missing or ambiguous')
  p=ps[0];products.append(p)
 state['products']=[{k:p.get(k)for k in('id','article','name','updated','meta','buyPrice','salePrices','attributes','description')}for p in products];save()
 hrefs={p['meta']['href']:p['article']for p in products};filt='store='+store['meta']['href']+';stockMode=all;quantityMode=all'+''.join(';product='+h for h in hrefs)
 state['stock_rows']=pages('/report/stock/all',{'filter':filt});save()
 docs={}
 for p in products:
  for kind in('supply','enter'):
   value=get('/entity/'+kind,{'filter':'assortment='+p['meta']['href']+';store='+store['meta']['href']+';applicable=true','order':'moment,desc','limit':5,'expand':'rate.currency'})
   state.setdefault('document_coverage',[]).append({'article':p['article'],'kind':kind,'total':value['meta']['size'],'returned':len(value['rows']),'selection':'latest_five_matching_posted_MSK_documents'})
   for d in value['rows']:docs[(kind,d['id'])]=d
 for (kind,did),d in docs.items():
  positions=pages('/entity/'+kind+'/'+did+'/positions')
  matching=[v for v in positions if v.get('assortment',{}).get('meta',{}).get('href')in hrefs]
  rate=d.get('rate',{});currency=rate.get('currency',{});ch=currency.get('meta',{}).get('href');currency=curmap.get(ch,currency)
  state['documents'].append({'kind':kind,'id':did,'name':d.get('name'),'moment':d.get('moment'),'updated':d.get('updated'),'applicable':d.get('applicable'),'organization':d.get('organization'),'rate':rate,'currency':{k:currency.get(k)for k in('id','name','isoCode','code','rate','default','multiplicity')},'overhead':d.get('overhead'),'vatIncluded':d.get('vatIncluded'),'vatEnabled':d.get('vatEnabled'),'positions':[dict({k:v.get(k)for k in('id','quantity','price','discount','vat','vatEnabled','overhead','cost')},article=hrefs[v['assortment']['meta']['href']])for v in matching]})
  save()
 # Commission only; the WB request boundary cannot mutate campaigns or prices.
 wb=os.environ['WB_TOKEN_1'];claim=json.loads(base64.urlsafe_b64decode(wb.split('.')[1]+'==='));identity=db.api('GET','analytics_snapshots',{'cabinet':'eq.token_1','source':'eq.seller_identity','status':'eq.complete','select':'payload','limit':100})
 if claim.get('exp',0)<=time.time()or claim.get('t')is not False or{r['payload'].get('sid')for r in identity}!={claim.get('sid')}:raise PermissionError('OOO identity mismatch')
 host='common-api.wildberries.ru';path='/api/v1/tariffs/commission';pause='wb-pause:'+hashlib.sha256((wb+host+path).encode()).hexdigest();until=float((db.get(pause)or{}).get('until',0))
 if until>time.time():state['commission']={'status':'deferred_shared_quota','until':until}
 else:
  r=requests.get('https://'+host+path,params={'locale':'ru'},headers={'Authorization':wb},timeout=(10,45),allow_redirects=False)
  if r.status_code==200:
   value=r.json();state['commission']={'status':'complete','observed_at':stamp(),'rows':[v for v in value.get('report',value.get('data',[]))if v.get('subjectID')==50]}
  else:state['commission']={'status':'unavailable','http_status':r.status_code,'observed_at':stamp()}
  if r.status_code==429:
   delay=max(60,float(r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or 60));value={'until':time.time()+delay+3,'basis':'provider_header'};db.update(pause,value)if db.get(pause)else db.once(pause,value)
 # Backfill is required for new SKU119/671, absent from the older filtered cache.
 ids=set(auth['cohort_ids']);host='statistics-api.wildberries.ru'
 def statistic(kind):
  key=ROOT+':'+kind;old=db.get(key)or{}
  if old.get('status')=='complete':return old['rows']
  path='/api/v1/supplier/'+kind;pause='wb-pause:'+hashlib.sha256((wb+host+path).encode()).hexdigest()
  for attempt in range(3):
   until=float((db.get(pause)or{}).get('until',0))
   while time.time()<until:time.sleep(min(30,until-time.time()+.1))
   r=requests.get('https://'+host+path,params={'dateFrom':'2026-10-19T00:00:00','flag':0},headers={'Authorization':wb},timeout=(10,90),allow_redirects=False)
   raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
   try:delay=float(raw or 0)
   except ValueError:delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):
    value={'until':time.time()+max(60,delay)+3,'basis':'provider_header'};db.update(pause,value)if db.get(pause)else db.once(pause,value)
   if r.status_code==429:continue
   if r.status_code!=200:raise RuntimeError('Statistics read HTTP '+str(r.status_code))
   rows=r.json()
   if not isinstance(rows,list)or len(rows)>=80000:raise RuntimeError('Read completeness limit')
   fields=('srid','nmId','date','lastChangeDate','isCancel')if kind=='orders'else('srid','nmId','date','lastChangeDate','saleID')
   rows=[{k:v.get(k)for k in fields}for v in rows if v.get('nmId')in ids]
   value={'status':'complete','observed_at':stamp(),'rows':rows};db.update(key,value)if db.get(key)else db.once(key,value);return rows
  raise RuntimeError('Statistics quota pending')
 orders=statistic('orders');sales=statistic('sales');latest={}
 for row in sales:
  if not row.get('srid'):continue
  val=(row.get('lastChangeDate',''),row.get('date',''),str(row.get('saleID','')).startswith('R'))
  if val>=latest.get(row['srid'],('','','')):latest[row['srid']]=val
 unique={}
 for row in orders:
  if row.get('srid')and row.get('lastChangeDate','')>=unique.get(row['srid'],{}).get('lastChangeDate',''):unique[row['srid']]=row
 cohorts={}
 for name,start,end in [('old_mature','2026-10-19','2026-11-14'),('recent_maturing','2026-11-15','2026-11-25'),('recent_unmatured','2026-11-26','2026-12-02'),('last_three_order_days','2026-11-30','2026-12-02')]:
  values={nm:{'nm':nm,'ordered':0,'paid':0,'returned':0,'cancelled':0,'unresolved':0,'closed':0}for nm in ids}
  for srid,row in unique.items():
   if not start<=row.get('date','')[:10]<=end:continue
   v=values[row['nmId']];v['ordered']+=1
   if srid in latest:v['returned'if latest[srid][2]else'paid']+=1;v['closed']+=1
   elif row.get('isCancel'):v['cancelled']+=1;v['closed']+=1
   else:v['unresolved']+=1
  cohorts[name]={'from':start,'to':end,'rows':list(values.values())}
 state['cohorts']=cohorts
 state.update(status='complete',observed_at=stamp());save();print('Exact cost documents and commission evidence saved privately; no WB/MoySklad writes or Telegram')
if __name__=='__main__':main()
