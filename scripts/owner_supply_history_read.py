"""Bounded read-only supply history for exact private article inputs; no business writes."""
import json,os,re,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp
from china_moysklad_read import read_stock
from moysklad_warehouses import select_store
BASE='https://api.moysklad.ru/api/remap/1.2'

def main():
 root=os.environ['OWNER_READ_ROOT'];assert root.startswith('china_agent:owner_')
 c=Cache();scope=c.get(root+':request');assert scope and scope['owner_id']==5122667182 and scope['read_only']
 assert datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if(c.get(root+':result')or{}).get('status')=='complete':print('Existing complete result; no replay');return
 out=dict(status='reading',started_at=stamp(),rows=[],errors={},moysklad_writes=0,wb_calls=0,telegram_calls=0)
 def save():c.put(root+':result',out)
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  assert private or u.hostname=='api.moysklad.ru'and m=='GET','Read-only history scope'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def get(path,params=None):
  assert path in('/entity/product','/entity/supply','/entity/store')or re.fullmatch(r'/entity/supply/[0-9a-f-]{36}/positions',path)
  for attempt in range(3):
   r=requests.get(BASE+path,params=params or{},headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip','Accept':'application/json;charset=utf-8'},timeout=(10,45),allow_redirects=False)
   if(r.status_code==429 or r.status_code>=500)and attempt<2:time.sleep(3*(attempt+1));continue
   assert r.ok,'MoySklad HTTP '+str(r.status_code);j=r.json();assert not j.get('errors');return j
 def pages(path,params=None,maxrows=5000):
  rows=[];total=None
  while True:
   j=get(path,dict(params or{},limit=100,offset=len(rows)));size=j['meta']['size'];assert type(size)is int and size<=maxrows,'History exceeds bounded coverage'
   assert total is None or total==size,'History changed during pagination';total=size;part=j['rows'];rows+=part
   if len(rows)==total:return rows
   assert part and len(rows)<total,'Incomplete pagination'
 try:
  save();arts=scope['articles'];assert 0<len(arts)<=20 and len(set(arts))==len(arts)
  stores=pages('/entity/store');store=select_store(stores,scope['warehouse_role']);store_href=store['meta']['href'];names={r['meta']['href']:r['name']for r in stores}
  stock=read_stock(arts,scope['warehouse_role']);assert stock['coverage_complete'];out['stock']=stock;save()
  positions={}
  for article in arts:
   try:
    ps=pages('/entity/product',{'filter':'article='+article});ps=[p for p in ps if p.get('article','').casefold()==article.casefold()];assert len(ps)==1,'Product missing or ambiguous';p=ps[0];href=p['meta']['href'];assert href==BASE+'/entity/product/'+p['id']
    docs=pages('/entity/supply',{'filter':'assortment='+href,'order':'moment,asc'},maxrows=1000);assert len({d['id']for d in docs})==len(docs)
    entries=[]
    for d in docs:
     if not d.get('applicable'):continue
     if d['id']not in positions:positions[d['id']]=pages('/entity/supply/'+d['id']+'/positions',maxrows=10000)
     matched=[z for z in positions[d['id']]if z['assortment']['meta']['href']==href];assert matched,'Document assortment filter mismatch'
     quantity=sum(z['quantity']for z in matched);assert quantity>0
     wh=d['store']['meta']['href'];entries.append(dict(id=d['id'],number=d['name'],moment=d['moment'],quantity=quantity,warehouse=names.get(wh),warehouse_href=wh,url=d.get('meta',{}).get('uuidHref'),applicable=True))
    entries.sort(key=lambda d:(d['moment'],d['id']));msk=[d for d in entries if d['warehouse_href']==store_href]
    out['rows'].append(dict(article=article,product_id=p['id'],document_count=len(docs),posted_count=len(entries),msk_posted_count=len(msk),unposted_count=sum(not d.get('applicable')for d in docs),first_msk=msk[0]if msk else None,last_msk=msk[-1]if msk else None,total_msk=sum(d['quantity']for d in msk),latest_any_warehouse=entries[-1]if entries else None,msk_receipts=msk,coverage_complete=True,observed_at=stamp()))
   except Exception as ex:out['errors'][article]=type(ex).__name__+': '+str(ex)[:180]
   save()
  out.update(status='complete'if not out['errors']and len(out['rows'])==len(arts)else'partial',completed_at=stamp());save();print(json.dumps(dict(status=out['status'],rows=len(out['rows']),error_count=len(out['errors']),business_writes=0)))
 except Exception as ex:out.update(status='failed',reason=type(ex).__name__+': '+str(ex)[:180],completed_at=stamp());save();raise

if __name__=='__main__':main()