"""One exact private owner-approved card text/characteristic update and readback."""
import copy,json,os,re,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp

def dims(c):return {k:c.get('dimensions',{}).get(k)for k in('length','width','height','weightBrutto')}
def chars(c):return {str(x['id']):x['value']for x in c.get('characteristics',[])}
def sizes(c):return sorted([{k:z.get(k)for k in('chrtID','techSize','wbSize','skus')}for z in c['sizes']],key=lambda z:z['chrtID'])
def documents(c):
 d=c.get('documents');return None if d is None else dict(excludeDocuments=d.get('excludeDocuments',False),items=[{k:v for k,v in x.items()if k not in('verdict','overallVerdict','createdAt','updatedAt')}for x in d.get('items',[])])
def edit_projection(c):return dict(nmID=c['nmID'],vendorCode=c['vendorCode'],brand=c.get('brand',''),title=c.get('title',''),description=c.get('description',''),dimensions=dims(c),characteristics=chars(c),sizes=sizes(c),documents=documents(c),kizMarked=c.get('kizMarked',False))
def protected(c):return {k:copy.deepcopy(c.get(k))for k in('nmID','vendorCode','imtID','nmUUID','subjectID','brand','photos','video','tags','needKiz','kizMarked')}|dict(dimensions=dims(c),sizes=sizes(c),documents=documents(c))

def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();root=os.environ['OWNER_APPLY_ROOT'];a=c.get(root+':approval')
 def authority():
  assert a and c.get(root+':approval')==a and a['execution_authorized']and a['owner_id']==5122667182 and a['cabinet']=='token_3'
  assert a['scope']=='title_description_characteristics_only'and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 authority()
 review=c.get(a['review_source_key']);assert review and review['status']=='complete'and review['card']['nmID']==a['nm_id']and review['card']['vendorCode']==a['article']
 barcodes=[sku for z in review['card']['sizes']for sku in z['skus']];assert barcodes
 if c.get(root+':execution'):print('Existing execution preserved; no replay');return
 e=dict(status='preflight',created_at=stamp(),wb_writes=0,photo_writes=0,price_writes=0,stock_writes=0,telegram_calls=0)
 assert c.create(root+':execution',e)
 def save():
  for attempt in range(3):
   try:c.put(root+':execution',e);return
   except requests.RequestException:
    if attempt==2:raise
    time.sleep(2)
 original=requests.sessions.Session.request;permitted=None
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  read=(u.hostname=='content-api.wildberries.ru'and(m=='POST'and u.path in('/content/v2/get/cards/list','/content/v2/cards/error/list')or m=='GET'and re.fullmatch(r'/content/v2/object/charcs/[0-9]+',u.path))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter')
  write=u.hostname=='content-api.wildberries.ru'and permitted==(m,u.path,kw.get('json'))
  assert private or read or write,'Endpoint outside approved content scope'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(method,path,body=None,params=None,host='content-api.wildberries.ru',write=False):
  if write:authority();assert permitted==(method,path,body)
  for attempt in range(1 if write else 3):
   time.sleep(.8)
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60),allow_redirects=False)
   except requests.RequestException:raise ValueError('Content update transport uncertain'if write else'Content read transport failed')from None
   if r.status_code==429 and not write and attempt<2:
    wait=float(r.headers.get('X-Ratelimit-Retry',r.headers.get('Retry-After',30)));assert wait<=120,'Provider retry beyond bounded verification';time.sleep(max(wait,10));continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def card():
  for delay in(0,5,10):
   if delay:time.sleep(delay)
   for search in tuple(barcodes)+(a['article'],str(a['nm_id'])):
    j=api('POST','/content/v2/get/cards/list',{'settings':{'cursor':{'limit':100},'filter':{'textSearch':search,'withPhoto':-1}}})
    rows=[r for r in j['cards']if r['nmID']==a['nm_id']and r['vendorCode']==a['article']];assert len(rows)<=1,'Exact card ambiguous'
    if rows:return rows[0]
  raise ValueError('Exact card temporarily unavailable')
 def price():
  for off in range(0,10000,1000):
   rows=api('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];found=[r for r in rows if r['nmID']==a['nm_id']]
   if found:assert len(found)==1 and found[0]['vendorCode']==a['article'];return found[0]
   if len(rows)<1000:break
  raise ValueError('Exact price row unavailable')
 try:
  validate_identity(c,WB());before=card();baseline=c.get(a['review_source_key']);assert baseline and baseline['status']=='complete'
  assert edit_projection(before)==edit_projection(baseline['card']),'Card changed since owner review; no stale overwrite'
  schema=api('GET','/content/v2/object/charcs/'+str(before['subjectID']))['data'];schema={str(r['charcID']):r for r in schema}
  values=chars(before);assert len(values)==len(before['characteristics'])and set(a['characteristic_updates'])<=set(values)
  values.update(a['characteristic_updates']);assert set(values)<=set(schema),'Current characteristic no longer in schema'
  for ident,value in values.items():
   s=schema[ident]
   if s['charcType']==4:assert type(value)in(int,float)
   else:assert isinstance(value,list)and all(isinstance(z,str)for z in value)and(s['maxCount']<=0 or len(value)<=s['maxCount'])
  assert 0<len(a['title'])<=60 and 0<len(a['description'])<=5000
  body=dict(nmID=before['nmID'],vendorCode=before['vendorCode'],brand=before.get('brand',''),title=a['title'],description=a['description'],dimensions=dims(before),kizMarked=before.get('kizMarked',False),characteristics=[dict(id=int(ident),value=value)for ident,value in values.items()],sizes=[{k:v for k,v in z.items()if k in('chrtID','techSize','wbSize','skus')}for z in before['sizes']])
  if documents(before)is not None:body['documents']=documents(before)
  expected=copy.deepcopy(before);expected.update(title=a['title'],description=a['description'],characteristics=[dict(id=int(ident),value=value)for ident,value in values.items()])
  p=price();fresh=card();assert edit_projection(fresh)==edit_projection(before)and protected(fresh)==protected(before),'Concurrent card change'
  e.update(before=before,price_before=p,request=[body],preflight_at=stamp(),expected_characteristics=values);save();authority()
  journal=root+':submission';assert c.create(journal,dict(status='submitting',request=[body],submitted_at=stamp())),'Existing submission; never replay'
  permitted=('POST','/content/v2/cards/update',[body]);e.update(status='submitting',wb_writes=1,submitted_at=stamp());save()
  try:response=api('POST','/content/v2/cards/update',[body],write=True)
  finally:permitted=None
  assert isinstance(response,dict)and response.get('error')is False,'WB rejected update'
  e.update(status='accepted_pending_readback',response=response);save();c.put(journal,dict(status='accepted',request=[body],response=response,submitted_at=e['submitted_at']))
  for delay in(3,10,20,30,30,30,30,30):
   time.sleep(delay);after=card();e['last_observed_card']=after;e['last_read_at']=stamp()
   if edit_projection(after)==edit_projection(expected):
    assert protected(after)==protected(before),'Protected fields changed';e.update(status='verified',after=after,verified_at=stamp(),protected_fields_unchanged=True,price_after=price());e['price_unchanged']=e['price_after']==p;save();c.put(journal,dict(status='verified',request=[body],response=response,verified_at=e['verified_at']));break
   save()
  else:
   err=api('POST','/content/v2/cards/error/list',{'cursor':{'limit':100},'order':{'ascending':False}});e.update(status='accepted_not_verified',error_list=err,completed_at=stamp());save()
  print(json.dumps({k:e.get(k)for k in('status','wb_writes','photo_writes','price_writes','stock_writes','telegram_calls','protected_fields_unchanged','price_unchanged')}))
 except Exception as ex:e.update(status='uncertain'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:220],completed_at=stamp());save();raise

if __name__=='__main__':main()