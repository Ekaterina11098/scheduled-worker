"""Owner requested live inventory for ten exact China seller articles. Read-only."""
import os,json,time,requests
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_screen10_stock:2026-12-01:v1'
ARTS=['23-Zont-pink','36-EthelBag-brown','123-EmraBag-black','153-ConsuelaBag-black','400-CymeBag-brown','472-StellaBag-beige','482-RiginaBag-red','543-AnikaBag-coffee','614-MayaBag-black','616-MayaBag-black']
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();prior=c.get(ROOT+':collection')
 if prior:print(json.dumps(dict(existing=True,status=prior['status'])));return
 validate_identity(c,WB());e=dict(status='reading',articles=ARTS,data={},errors={},started_at=stamp(),wb_writes=0,moysklad_writes=0,telegram_calls=0);assert c.create(ROOT+':collection',e)
 original=requests.sessions.Session.request
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  wb=(u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')or(u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/')))or(u.hostname=='statistics-api.wildberries.ru'and m=='GET'and u.path=='/api/v1/supplier/stocks')
  assert private or ms or wb,'Read-only endpoints only';return original(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 def stage(key,fn):
  try:e['data'][key]=fn()
  except Exception as ex:e['errors'][key]=str(ex)[:220]if isinstance(ex,(ValueError,RuntimeError,AssertionError))else type(ex).__name__
  save()
 def api(host,path,method='GET',params=None,body=None):
  time.sleep(1);r=requests.request(method,'https://'+host+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,45));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 def prices():
  rows=[]
  for offset in range(0,4000,1000):
   part=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params=dict(limit=1000,offset=offset))['data']['listGoods'];rows.extend(z for z in part if z['vendorCode'].casefold()in {a.casefold()for a in ARTS})
   if len(part)<1000:break
  return dict(observed_at=stamp(),rows=rows,missing_articles=[a for a in ARTS if a.casefold()not in {r['vendorCode'].casefold()for r in rows}])
 stage('prices',prices)
 stage('stock_msk',lambda:read_stock(ARTS,'msk'))
 stage('stock_gua',lambda:read_stock(ARTS,'guangzhou'))
 stage('warehouses',lambda:dict(observed_at=stamp(),rows=api('marketplace-api.wildberries.ru','/api/v3/warehouses')))
 def published():
  chars=sorted({s['sizeID']for g in e['data']['prices']['rows']for s in g['sizes']});out=[]
  for w in e['data']['warehouses']['rows']:
   if w.get('isDeleting'):continue
   out.append(dict(warehouse_id=w['id'],observed_at=stamp(),**api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(w['id']),'POST',body={'chrtIds':chars})))
  return out
 stage('published',published)
 def fbo():
  ids={g['nmID']for g in e['data']['prices']['rows']}
  raw=api('statistics-api.wildberries.ru','/api/v1/supplier/stocks',params=dict(dateFrom='2026-01-01'))
  assert isinstance(raw,list);return dict(observed_at=stamp(),rows=[r for r in raw if r.get('nmId')in ids])
 stage('fbo',fbo)
 e.update(status='complete'if not e['errors']else'partial',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],errors=e['errors'],wb_writes=0,moysklad_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
