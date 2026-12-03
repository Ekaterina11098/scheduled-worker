"""Read exact private article sales and full physical FBW reports in three cabinets."""
import base64,collections,hashlib,json,math,os,re,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp

def norm(v):return str(v or '').strip().casefold().replace('–','-').replace('—','-')
def kind(v):
 s=norm(v)
 return 'fbs'if 'продав' in s else 'fbo'if 'wb'in s or 'вб'in s or 'wildberries'in s else 'unknown'

def main():
 root=os.environ['OWNER_READ_ROOT'];c=Cache();scope=c.get(root+':request');assert scope and scope['owner_id']==5122667182 and scope['read_only']
 assert datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if(c.get(root+':result')or{}).get('status')=='complete':print('Existing complete result');return
 out=dict(status='reading',started_at=stamp(),period_from=scope['period_from'],period_to=scope['period_to'],cabinets={},errors={},wb_writes=0,telegram_calls=0)
 def save():c.put(root+':result',out)
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  read=(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'or u.hostname=='statistics-api.wildberries.ru'and m=='GET'and u.path=='/api/v1/supplier/sales'or u.hostname=='seller-analytics-api.wildberries.ru'and m=='GET'and(u.path=='/api/v1/warehouse_remains'or re.fullmatch(r'/api/v1/warehouse_remains/tasks/[0-9a-f-]+/(status|download)',u.path)))
  assert private or read,'Outside read-only scope';return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(token,host,path,params=None):
  pausekey='wb-pause:'+hashlib.sha256((token+host+path).encode()).hexdigest()
  saved=c.get(pausekey)or{};wait=float(saved.get('until',0))-time.time()
  assert wait<150,'Existing provider pause exceeds bounded read'
  if wait>0:time.sleep(wait+1)
  for attempt in range(2):
   r=requests.get('https://'+host+path,params=params,headers={'Authorization':token},timeout=(10,90),allow_redirects=False)
   if r.status_code==429:
    raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')or'60'
    try:delay=float(raw)
    except ValueError:delay=60
    if delay>time.time()-86400:delay=max(0,delay-time.time())
    delay=max(60,delay)+3;c.put(pausekey,dict(until=time.time()+delay,basis='provider_header'))
    if attempt==0 and delay<=150:time.sleep(delay);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
  raise ValueError('Provider read unavailable')
 def identity(token,cabinet):
  raw=token.split('.')[1];claims=json.loads(base64.urlsafe_b64decode(raw+'='*(-len(raw)%4)));assert claims.get('exp',0)>time.time()
  r=requests.get(c.url.rsplit('/',1)[0]+'/analytics_snapshots',params=dict(cabinet='eq.'+cabinet,source='eq.seller_identity',status='eq.complete',select='payload',limit=100),headers=c.h,timeout=30);assert r.ok
  assert {str(v['payload'].get('sid'))for v in r.json()}=={str(claims['sid'])},'Seller identity mismatch'
 def call(label,part,fn):
  try:fn()
  except Exception as ex:out['errors'][label+':'+part]=type(ex).__name__+': '+str(ex)[:180]
  save()
 arts={norm(a):a for a in scope['articles']};assert len(arts)==6
 tokens={s['cabinet']:os.environ[s['token_env']]for s in scope['cabinets']}
 try:
  save()
  for s in scope['cabinets']:
   label=s['cabinet'];token=tokens[label];identity(token,label);entry=dict(name=s['name'],identity_verified=True,rows={a:dict(article=a,nm_ids=[],sales=0,returns=0,net=0,fbo_sales=0,fbo_returns=0,fbs_sales=0,fbs_returns=0,unknown_sales=0,unknown_returns=0,last_sale=None,last_fbo_sale=None)for a in scope['articles']});out['cabinets'][label]=entry
   def start():
    params=dict(locale='ru',groupBySa='true',groupByNm='true',groupByBarcode='false',groupBySize='false',filterPics=0,filterVolume=0)
    raw=api(token,'seller-analytics-api.wildberries.ru','/api/v1/warehouse_remains',params);task=raw['data']['taskId'];assert re.fullmatch('[0-9a-f-]{36}',task);entry['fbo_task']=dict(id=task,created_at=stamp())
   call(label,'fbo_create',start)
  for s in scope['cabinets']:
   label=s['cabinet'];token=tokens[label];entry=out['cabinets'][label]
   def sales():
    records={};cursor=scope['period_from']+'T00:00:00';total=0
    for page in range(5):
     raw=api(token,'statistics-api.wildberries.ru','/api/v1/supplier/sales',dict(dateFrom=cursor,flag=0));assert isinstance(raw,list);total+=len(raw)
     for r in raw:
      ident=r.get('saleID');assert ident,'Sale identity missing'
      if ident not in records or r.get('lastChangeDate','')>=records[ident].get('lastChangeDate',''):records[ident]=r
     if len(raw)<80000:break
     nxt=raw[-1]['lastChangeDate'];assert nxt>cursor;cursor=nxt;time.sleep(61)
    else:raise ValueError('Sales pagination incomplete')
    matched=[]
    for r in records.values():
     a=arts.get(norm(r.get('supplierArticle')));day=str(r.get('date',''))[:10]
     if not a or not scope['period_from']<=day<=scope['period_to']:continue
     sid=r['saleID'];assert sid[0]in('S','R'),'Unknown sale/return classification';ret=sid.startswith('R');name='returns'if ret else'sales';v=entry['rows'][a];v[name]+=1;v[kind(r.get('warehouseType'))+'_'+name]+=1;nm=int(r.get('nmId',r.get('nmID',0)));assert nm>0
     if nm not in v['nm_ids']:v['nm_ids'].append(nm)
     if not ret:
      v['last_sale']=max(v['last_sale']or'',r['date'])
      if kind(r.get('warehouseType'))=='fbo':v['last_fbo_sale']=max(v['last_fbo_sale']or'',r['date'])
     matched.append({k:r.get(k)for k in('saleID','date','lastChangeDate','nmId','supplierArticle','warehouseType','warehouseName','srid')})
    for v in entry['rows'].values():v['net']=v['sales']-v['returns'];v['nm_ids'].sort()
    entry.update(sales_complete=True,sales_observed_at=stamp(),sales_received=total,sales_unique=len(records),sales_matched=matched)
   call(label,'sales',sales)
   def catalogue():
    found=[]
    for off in range(0,10000,1000):
     raw=api(token,'discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',dict(limit=1000,offset=off))['data']['listGoods']
     found.extend(dict(nm_id=g['nmID'],article=arts[norm(g['vendorCode'])])for g in raw if norm(g['vendorCode'])in arts)
     if len(raw)<1000:break
    else:raise ValueError('Goods pagination incomplete')
    entry['catalogue']=found
    for r in found:
     v=entry['rows'][r['article']]
     if r['nm_id']not in v['nm_ids']:v['nm_ids'].append(r['nm_id'])
    entry['catalogue_complete']=True
   call(label,'catalogue',catalogue)
  for s in scope['cabinets']:
   label=s['cabinet'];token=tokens[label];entry=out['cabinets'][label]
   def fbo():
    task=entry['fbo_task']['id'];path='/api/v1/warehouse_remains/tasks/'+task
    for attempt in range(6):
     raw=api(token,'seller-analytics-api.wildberries.ru',path+'/status');status=raw['data']['status']
     if status=='done':break
     assert status in('new','processing'),'Unexpected report status';time.sleep(20)
    else:raise ValueError('WB report still pending')
    raw=api(token,'seller-analytics-api.wildberries.ru',path+'/download');raw=[]if raw is None else raw;assert isinstance(raw,list)
    seen=set();matched=[]
    for r in raw:
     a=arts.get(norm(r.get('vendorCode')))
     if not a:continue
     nm=r['nmId'];assert nm not in seen,'Duplicate grouped nm';seen.add(nm);wh={}
     for w in r['warehouses']:
      name=w['warehouseName'];q=w['quantity'];assert name not in wh and type(q)in(int,float)and math.isfinite(q)and q>=0 and int(q)==q;wh[name]=int(q)
     physical=wh.get('Всего находится на складах')
     if physical is None:physical=sum(q for n,q in wh.items()if not n.startswith('В пути')and not n.startswith('Всего')and n!='Маркетплейс')
     v=entry['rows'][a];v['fbo_stock']=v.get('fbo_stock',0)+physical
     v['to_client']=v.get('to_client',0)+sum(q for n,q in wh.items()if n.startswith('В пути к'))
     v['from_client']=v.get('from_client',0)+sum(q for n,q in wh.items()if n.startswith('В пути от'))
     if nm not in v['nm_ids']:v['nm_ids'].append(nm)
     matched.append(dict(article=a,nm_id=nm,warehouses=wh,physical=physical))
    for v in entry['rows'].values():
     v.setdefault('fbo_stock',0);v.setdefault('to_client',0);v.setdefault('from_client',0);v['nm_ids'].sort()
    entry.update(fbo_complete=True,fbo_observed_at=stamp(),fbo_report_rows=len(raw),fbo_matched=matched)
   if 'fbo_task'in entry:call(label,'fbo_download',fbo)
  out.update(status='complete'if not out['errors']and all(v.get('fbo_complete')and v.get('sales_complete')and v.get('catalogue_complete')for v in out['cabinets'].values())else'partial',completed_at=stamp());save();print(json.dumps(dict(status=out['status'],cabinets=len(out['cabinets']),errors=len(out['errors']),business_writes=0)))
 except Exception as ex:out.update(status='failed',reason=type(ex).__name__+': '+str(ex)[:180],completed_at=stamp());save();raise

if __name__=='__main__':main()