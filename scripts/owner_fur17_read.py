"""Read only owner17 incoming fur positions, exact prices/stock and existing ad routes."""
import json,os,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock,BASE
KEY='china_agent:owner_fur17:2026-12-01:v1'
def main():
 c=Cache();scope=c.get(KEY+':request')['scope'];ids={x['nm_id']for x in scope};assert len(ids)==17
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 if c.get(KEY+':collection'):print('Read journal already exists; no repeated polling');return
 validate_identity(c,WB());e=dict(status='reading',started_at=stamp(),data={},errors={},wb_writes=0,moysklad_writes=0,telegram_calls=0);assert c.create(KEY+':collection',e)
 original=requests.sessions.Session.request
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru' and m=='GET' and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all','/api/remap/1.2/entity/move')
  wb=(u.hostname=='marketplace-api.wildberries.ru' and (m=='GET' and u.path=='/api/v3/warehouses' or m=='POST' and u.path.startswith('/api/v3/stocks/')))or(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET' and u.path=='/api/v2/list/goods/filter')or(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path=='/api/advert/v2/adverts'or m=='POST'and u.path=='/api/advert/v1/bids/min'))
  assert private or ms or wb,'Read-only endpoint guard';return original(s,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(KEY+':collection',json.loads(json.dumps(e)))
 def stage(k,fn):
  try:e['data'][k]=fn()
  except Exception as ex:e['errors'][k]=str(ex)[:220]if isinstance(ex,(RuntimeError,ValueError,AssertionError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  time.sleep(1)
  r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,45))
  if not r.ok:raise ValueError(path+' HTTP '+str(r.status_code))
  return r.json()
 def price():
  rows=[]
  for offset in range(0,4000,1000):
   page=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':offset})['data']['listGoods'];rows.extend(g for g in page if g['nmID']in ids)
   if len(page)<1000:break
  assert {r['nmID']for r in rows}==ids;return dict(observed_at=stamp(),rows=rows)
 stage('prices',price)
 stage('stock_msk',lambda:read_stock([r['article']for r in scope],'msk'))
 stage('warehouses',lambda:dict(observed_at=stamp(),rows=api('marketplace-api.wildberries.ru','/api/v3/warehouses')))
 def published():
  chars=sorted({x for r in scope for x in r['size_ids']});out=[]
  for w in e['data']['warehouses']['rows']:
   if w.get('isDeleting'):continue
   try:out.append(dict(warehouse_id=w['id'],name=w.get('name'),observed_at=stamp(),**api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),'POST',body={'chrtIds':chars})))
   except Exception as ex:out.append(dict(warehouse_id=w['id'],error=str(ex)[:120]))
  return out
 stage('published',published)
 stage('campaigns',lambda:dict(observed_at=stamp(),**api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':'40945478,41325622,40945502,40964981'})))
 def quotes():
  out=[]
  for cid,word,placement in [(40945478,'Panama','recommendations'),(41325622,'Panama','search'),(40945502,'Manizhka','recommendations'),(40964981,'Scarf','recommendations')]:
   ns=[r['nm_id']for r in scope if word in r['article']];kind='recommendation'if placement=='recommendations'else'search'
   try:out.append(dict(campaign_id=cid,placement=placement,observed_at=stamp(),**api('advert-api.wildberries.ru','/api/advert/v1/bids/min','POST',body=dict(advert_id=cid,nm_ids=ns,payment_type='cpc',placement_types=[kind]))))
   except Exception as ex:out.append(dict(campaign_id=cid,placement=placement,error=str(ex)[:140]))
  return out
 stage('minimums',quotes)
 def moves():
  r=requests.get(BASE+'/entity/move',params={'filter':'moment>=2026-11-25 00:00:00','order':'moment,desc','limit':100,'expand':'positions.assortment'},headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip'},timeout=(10,55));assert r.ok,'Movement read HTTP '+str(r.status_code);j=r.json();out=[]
  for m in j['rows']:
   pos=m.get('positions',{});rows=pos.get('rows',[])
   if pos.get('meta',{}).get('size')!=17 or len(rows)!=17:continue
   if sum(z.get('quantity',0)for z in rows)!=100:continue
   out.append({k:m.get(k)for k in('id','name','moment','applicable')}|dict(sourceStore=m.get('sourceStore'),targetStore=m.get('targetStore'),positions=[dict(quantity=z.get('quantity'),article=z.get('assortment',{}).get('article'),code=z.get('assortment',{}).get('code'),name=z.get('assortment',{}).get('name'))for z in rows]))
  return dict(observed_at=stamp(),recent_document_coverage=j.get('meta',{}).get('size',0)<=100,candidates=out)
 stage('movement',moves)
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0,moysklad_writes=0,telegram_calls=0)))
if __name__=='__main__':main()

