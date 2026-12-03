"""Read one product's stock origin and matching documents only; no external mutations."""
import json,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_341_origin:2026-12-03:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request')
 assert scope and scope['owner_id']==5122667182 and scope['read_only'] and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 if(c.get(ROOT+':result')or{}).get('completed_at'):print('Existing diagnostic retained');return
 e=dict(status='reading',started_at=stamp(),wb_writes=0,telegram_calls=0,moysklad_writes=0,errors={})
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  assert private or m=='GET'and u.hostname=='api.moysklad.ru'and u.path.startswith('/api/remap/1.2/'),'Read-only MS origin guard'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':result',e)
 base='https://api.moysklad.ru/api/remap/1.2'
 def get(path,params=None):
  time.sleep(.4);r=requests.get(base+path,params=params,headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip'},timeout=(10,45),allow_redirects=False)
  assert r.ok,path+' HTTP '+str(r.status_code)
  return r.json()
 def pages(path,params):
  rows=[];offset=0
  for page in range(10):
   d=get(path,dict(params,limit=100,offset=offset));part=d.get('rows');assert isinstance(part,list);rows+=part;offset+=len(part)
   if offset>=d.get('meta',{}).get('size',offset):return rows
   assert part
  raise ValueError('Bounded pagination incomplete')
 def summary(d,product):
  out={k:d.get(k)for k in('id','name','moment','created','updated','applicable','description','state','store','sourceStore','targetStore','deleted')}
  out['type']=d['meta']['type'];out['href']=d['meta']['href']
  if isinstance(d.get('positions'),dict):
   out['positions']=[{k:p.get(k)for k in('quantity','reserve','shipped','price','discount')}for p in d['positions'].get('rows',[])if p.get('assortment',{}).get('meta',{}).get('href')==product]
  return out
 try:
  save();products=get('/entity/product',{'filter':'article='+scope['article'],'limit':2})['rows'];assert len(products)==1 and products[0]['article']==scope['article'];product=products[0]['meta']['href'];e['product']={k:products[0].get(k)for k in('id','article','code','name','updated')};e['product']['href']=product
  e['current']={role:read_stock([scope['article']],role)for role in('msk','guangzhou')};save()
  e['turnover']=pages('/report/turnover/byoperations',{'filter':'product='+product,'momentFrom':'2026-10-01 00:00:00','momentTo':'2026-12-03 23:59:59'})
  e['documents']=[]
  ops={r['operation']['meta']['href']for r in e['turnover']}
  for url in sorted(ops)[-20:]:
   u=urlparse(url);assert u.hostname=='api.moysklad.ru';d=get(u.path.removeprefix('/api/remap/1.2'),{'expand':'positions'})
   e['documents'].append(summary(d,product))
  save()
  try:
   orders=pages('/entity/customerorder',{'filter':'assortment='+product+';moment>=2026-10-01 00:00:00;isDeleted=true;isDeleted=false','expand':'positions','order':'updated,desc'})
   e['customerorders']=[summary(d,product)for d in orders]
  except Exception as ex:e['errors']['customerorders']=str(ex)[:180]
  e['historical_stock']=[]
  gz=base+'/entity/store/2233c6a7-d906-11f1-0a80-197e004df0d2'
  for moment in('2026-11-20 23:59:59','2026-11-27 23:59:59','2026-12-01 23:59:59','2026-12-02 23:59:59'):
   try:
    report=get('/report/stock/all',{'filter':'store='+gz+';product='+product+';moment='+moment+';stockMode=all;quantityMode=all','limit':100})
    e['historical_stock'].append({'moment':moment,'rows':[{k:r.get(k)for k in('article','stock','reserve','quantity','price')}for r in report.get('rows',[])]})
   except Exception as ex:e['errors']['stock:'+moment]=str(ex)[:180]
  e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],operations=len(e['turnover']),documents=len(e['documents']),customerorders=len(e.get('customerorders',[])),errors=e['errors'],moysklad_writes=0)))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:180],completed_at=stamp());save();raise
if __name__=='__main__':main()
