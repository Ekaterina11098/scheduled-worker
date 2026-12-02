"""Exact owner-authorized zeroing of one old blocked card's FBS balances; no deletion."""
import os,json,time,copy
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_539_zero_stock:2026-12-02:v1'
def main():
 c=Cache();auth=c.get(ROOT+':approval');assert auth['owner_id']==5122667182 and auth['execution_authorized']and auth['nm_id']==1473243449 and auth['article']=='539-AdaBag-coffee'
 def authority():assert c.get(ROOT+':approval')==auth and datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority();old=c.get(ROOT+':execution')
 if old:print(json.dumps(dict(status=old['status'],no_replay=True)));return
 validate_identity(c,WB());e=dict(status='preflight',started_at=stamp(),wb_writes=0,telegram_calls=0,card_writes=0,moysklad_writes=0,steps={},nm_id=auth['nm_id'],article=auth['article']);assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 original=requests.sessions.Session.request;permitted=None
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url)and m in('GET','POST','PATCH')
  read=u.hostname=='content-api.wildberries.ru'and m=='POST'and u.path in('/content/v2/get/cards/list','/content/v2/get/cards/trash')or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/'))or u.hostname=='seller-analytics-api.wildberries.ru'and m=='POST'and u.path=='/api/analytics/v1/stocks-report/wb-warehouses'
  write=u.hostname=='marketplace-api.wildberries.ru'and permitted==(m,u.path,kw.get('json'))
  assert private or read or write,'Outside one-card stock scope';return original(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None):
  time.sleep(.8);r=requests.request(method,'https://'+host+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def stocks(wh):
  r=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',dict(chrtIds=chars));assert isinstance(r.get('stocks'),list)
  assert all(x['chrtId']in chars and type(x['amount'])is int and x['amount']>=0 for x in r['stocks']);return {str(x['chrtId']):x['amount']for x in r['stocks']}
 try:
  found=[]
  for kind in('list','trash'):
   b=dict(settings=dict(sort=dict(ascending=False),cursor=dict(limit=100),filter=dict(textSearch=auth['article'],withPhoto=-1)))
   rr=api('content-api.wildberries.ru','/content/v2/get/cards/'+kind,'POST',b);found.extend((kind,x)for x in rr.get('cards',[])if x.get('nmID')==auth['nm_id'])
  assert len(found)==1,'Exact live/trash card identity ambiguous';location,card=found[0];assert card['vendorCode']==auth['article'];chars=sorted({x['chrtID']for x in card['sizes']});assert chars and all(type(x)is int for x in chars)
  e.update(card_location=location,card_backup=card,chrt_ids=chars);save()
  whs=api('marketplace-api.wildberries.ru','/api/v3/warehouses');assert isinstance(whs,list)and len({x['id']for x in whs})==len(whs);e['warehouses']=whs
  before={str(w['id']):stocks(w['id'])for w in whs};e['before']=before;save()
  try:
   rr=api('seller-analytics-api.wildberries.ru','/api/analytics/v1/stocks-report/wb-warehouses','POST',dict(nmIds=[auth['nm_id']],limit=250000,offset=0));rows=rr['data']['items'];assert len(rows)<250000 and all(x['nmId']==auth['nm_id']for x in rows);e['fbw']=dict(rows=rows,quantity=sum(x.get('quantity',0)for x in rows),observed_at=stamp(),complete=True)
  except Exception as ex:e['fbw']=dict(complete=False,error=str(ex)[:200])
  e['preflight_completed_at']=stamp();save()
  for w in whs:
   wh=str(w['id']);positive={ch:q for ch,q in before[wh].items()if q>0}
   if not positive:continue
   assert not w.get('isDeleting',False),'Positive inventory in deleting warehouse requires review';authority();assert stocks(w['id'])==before[wh],'Stock changed during preflight'
   body=dict(stocks=[dict(chrtId=int(ch),amount=0)for ch in positive]);assert all(x['chrtId']in chars and x['amount']==0 for x in body['stocks'])
   key=ROOT+':step:'+wh;step=dict(status='submitting',warehouse_id=w['id'],before=before[wh],request=dict(method='PUT',path='/api/v3/stocks/'+wh,body=body),submitted_at=stamp());assert c.create(key,step),'Never repeat existing write';e['steps'][wh]=key;save()
   permitted=('PUT','/api/v3/stocks/'+wh,body);e['wb_writes']+=1;save()
   try:
    r=requests.put('https://marketplace-api.wildberries.ru/api/v3/stocks/'+wh,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));step.update(http_status=r.status_code,status='accepted'if r.ok else'rejected')
    if not r.ok:step['response']=r.text[:700]
   except Exception as ex:step.update(status='uncertain',error=type(ex).__name__)
   finally:permitted=None;c.put(key,step)
   for delay in(0,2,4,8):
    if delay:time.sleep(delay)
    after=stocks(w['id'])
    if all(after.get(ch,0)==0 for ch in positive):step.update(status='verified',after=after,verified_at=stamp());c.put(key,step);break
   assert step['status']=='verified','Zero stock not verified; no repeated PUT'
  after={str(w['id']):stocks(w['id'])for w in whs};assert all(all(q==0 for q in rows.values())for rows in after.values()),'Remaining FBS stock'
  time.sleep(8);second={str(w['id']):stocks(w['id'])for w in whs};assert all(all(q==0 for q in rows.values())for rows in second.values()),'Stock restored concurrently'
  e.update(status='verified',after=after,second_readback=second,zero_fbs_verified=True,removed_fbs_units=sum(sum(v.values())for v in before.values()),completed_at=stamp(),deletion_performed=False,replacement_created=False);save();print(json.dumps(dict(status=e['status'],removed_units=e['removed_fbs_units'],wb_writes=e['wb_writes'],fbw=e.get('fbw',{}).get('quantity'),telegram_calls=0)))
 except Exception as ex:e.update(status='uncertain'if e['wb_writes']else'blocked',reason=str(ex)[:300],completed_at=stamp());save();raise
if __name__=='__main__':main()
