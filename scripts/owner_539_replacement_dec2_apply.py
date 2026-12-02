"""One conditional original-code replacement from owner backup, photo and bounded FBS restoration."""
import os,json,time,copy,base64,hashlib
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
from owner_blocked6_clone26_apply import canonical
from owner_blocked6_suffixcopy26 import creation_errors
ROOT='china_agent:owner_539_replacement:2026-12-02:v1'
def main():
 c=Cache();auth=c.get(ROOT+':approval');dis=c.get(ROOT+':discovery');assert auth['execution_authorized']and auth['owner_id']==5122667182 and dis['status']=='complete'and not dis['old_card_present']and not dis['exact_original_vendor_cards']
 def authority():assert c.get(ROOT+':approval')==auth and datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority();assert not c.get(ROOT+':execution'),'Existing transaction; never recreate/reupload'
 validate_identity(c,WB());backup=c.get('china_agent:owner_blocked6_drafts_trash26:v1:drafts');item=next(x for x in backup['items']if x['nm_id']==auth['old_nm']);originalcard=item['before'];body=copy.deepcopy(item['restore_payload'])
 assert body[0]['variants'][0]['vendorCode']==auth['article']and originalcard['vendorCode']==auth['article']
 photo=c.get(ROOT+':photo');blob=base64.b64decode(photo['data']);assert len(blob)==photo['bytes']and hashlib.sha256(blob).hexdigest()==photo['sha256']
 e=dict(status='preflight',created_at=stamp(),steps={},wb_writes=0,telegram_calls=0,price_writes=0,moysklad_writes=0,source_backup='china_agent:owner_blocked6_drafts_trash26:v1:drafts',creation_body=body);assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 saved=requests.sessions.Session.request;permitted=None
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url)and m in('GET','POST','PATCH')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  read=u.hostname=='content-api.wildberries.ru'and m=='POST'and u.path in('/content/v2/get/cards/list','/content/v2/get/cards/trash','/content/v2/cards/error/list')or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path=='/api/v3/stocks/2126188')
  write=permitted==('json',u.hostname,m,u.path,kw.get('json'))or permitted==('photo',u.hostname,m,u.path,str((kw.get('headers')or{}).get('X-Nm-Id')))
  assert private or ms or read or write,'Exact replacement scope';return saved(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,b,trash=False):
  time.sleep(1);r=requests.post('https://content-api.wildberries.ru'+path,headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache'},json=b,timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);j=r.json();assert not j.get('error');return j
 def cards(text,trash=False):
  return api('/content/v2/get/cards/trash'if trash else'/content/v2/get/cards/list',dict(settings=dict(sort=dict(ascending=False),cursor=dict(limit=100),filter=dict(textSearch=text,withPhoto=-1))))['cards']
 def errors():return api('/content/v2/cards/error/list',dict(cursor=dict(limit=100),order=dict(ascending=False)))
 def submit_json(label,host,method,path,b):
  nonlocal permitted
  authority();key=ROOT+':step:'+label;step=dict(status='submitting',request=dict(method=method,path=path,body=b),submitted_at=stamp());assert c.create(key,step),'Never repeat mutation';e['steps'][label]=key;e['wb_writes']+=1;save();permitted=('json',host,method,path,b)
  try:
   r=requests.request(method,'https://'+host+path,headers={'Authorization':os.environ['WB_TOKEN_3']},json=b,timeout=(10,60));j=r.json()if r.content else None;step.update(http_status=r.status_code,response=j,status='accepted'if r.ok and not(isinstance(j,dict)and j.get('error'))else'rejected');c.put(key,step);assert step['status']=='accepted',str(j)[:350];return key,step
  finally:permitted=None
 try:
  for trash in(False,True):
   assert not any(x['nmID']==auth['old_nm']or x['vendorCode']==auth['article']for x in cards(auth['article'],trash)),'Old or replacement card still exists'
  oldbarcodes=sorted({sku for z in originalcard['sizes']for sku in z['skus']})
  for sku in oldbarcodes:assert not any(sku in z.get('skus',[])for x in cards(sku)for z in x['sizes']),'Original barcode still assigned'
  e['baseline_errors']=errors();e['preflight_completed_at']=stamp();save()
  key,step=submit_json('create','content-api.wildberries.ru','POST','/content/v2/cards/upload',body)
  new=None
  for attempt in range(36):
   found=[x for x in cards(auth['article'])if x['vendorCode']==auth['article']and x['nmID']!=auth['old_nm']];assert len(found)<=1
   if found:new=found[0];break
   err=errors();matches=creation_errors(err,auth['article']);e['creation_errors']=matches;save()
   assert not matches,'Creation error: '+str(matches)[:350];time.sleep(5)
  assert new,'Creation pending; do not repeat'
  assert canonical(new)==canonical(originalcard),'Created fields differ from preserved copy'
  nm=new['nmID'];e.update(new_nm=nm,new_card=new,created_verified_at=stamp());step.update(status='verified',after=new,verified_at=stamp());c.put(key,step);save()
  authority();key=ROOT+':step:photo';st=dict(status='submitting',nm_id=nm,photo_sha256=photo['sha256'],submitted_at=stamp());assert c.create(key,st);e['steps']['photo']=key;e['wb_writes']+=1;save();permitted=('photo','content-api.wildberries.ru','POST','/content/v1/media/file',str(nm))
  try:
   r=requests.post('https://content-api.wildberries.ru/content/v1/media/file',headers={'Authorization':os.environ['WB_TOKEN_3'],'X-Nm-Id':str(nm),'X-Photo-Number':'1'},files={'uploadfile':(photo['filename'],blob,photo['mime'])},timeout=(10,60));j=r.json();st.update(status='accepted'if r.ok and not j.get('error')else'rejected',http_status=r.status_code,response=j);c.put(key,st);assert st['status']=='accepted'
  finally:permitted=None
  for attempt in range(20):
   rows=[x for x in cards(str(nm))if x['nmID']==nm]
   if len(rows)==1 and len(rows[0].get('photos',[]))==1:
    new=rows[0];assert canonical(new)==canonical(originalcard);break
   time.sleep(3)
  else:raise ValueError('Photo readback pending; never reupload')
  st.update(status='verified',verified_at=stamp());c.put(key,st);e.update(new_card=new,photo_verified=True,status='stock_preflight');save()
  stock=read_stock([auth['article']],'msk');assert stock['coverage_complete']and stock['cost_currency']=='CNY';row=stock['rows'][0];free=row['stock']-row['reserve'];assert free>0
  whs=requests.get('https://marketplace-api.wildberries.ru/api/v3/warehouses',headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55)).json();assert any(w['id']==auth['stock_warehouse_id']and not w['isDeleting']for w in whs)
  chars=sorted({z['chrtID']for z in new['sizes']});assert len(chars)==1
  quantity=min(int(free),auth['previous_published_stock']);e.update(stock_msk=stock,target_stock=quantity,new_chrt_ids=chars);save()
  def wb_stock():
   rr=requests.post('https://marketplace-api.wildberries.ru/api/v3/stocks/2126188',headers={'Authorization':os.environ['WB_TOKEN_3']},json=dict(chrtIds=chars),timeout=(10,55));assert rr.ok;return rr.json()['stocks']
  before=wb_stock();e['stock_before']=before;save()
  key,st=submit_json('stock','marketplace-api.wildberries.ru','PUT','/api/v3/stocks/2126188',dict(stocks=[dict(chrtId=chars[0],amount=quantity)]))
  for delay in(0,2,4,8,12):
   if delay:time.sleep(delay)
   after=wb_stock()
   if any(x['chrtId']==chars[0]and x['amount']==quantity for x in after):break
  else:raise ValueError('New card stock synchronization pending; never replay accepted PUT')
  st.update(status='verified',after=after,verified_at=stamp());c.put(key,st);e.update(stock_after=after,stock_verified=True,new_card=[x for x in cards(str(nm))if x['nmID']==nm][0],status='verified',completed_at=stamp());save();print(json.dumps(dict(status=e['status'],new_nm=nm,stock=quantity,wb_writes=e['wb_writes'],price_writes=0,telegram_calls=0)))
 except Exception as ex:e.update(status='partial'if e['wb_writes']else'blocked',reason=str(ex)[:450],completed_at=stamp());save();raise
if __name__=='__main__':main()
