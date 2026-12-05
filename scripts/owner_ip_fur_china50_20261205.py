"""Exact owner-authorized IP increases; durable single submission; no advertising/messages."""
import time,os,json,base64,requests
from decimal import Decimal,ROUND_CEILING,ROUND_FLOOR
from datetime import datetime,timezone
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:owner_fur_china50:20261205:v1'
HOST='discounts-prices-api.wildberries.ru'
ITEMS=[(997991776,'37-FurManizhka-dbrown',2712,2768),(997991778,'39-FurManizhka-black',2712,2768),(493938316,'1-FurPanama-grey',1211,1243),(493938318,'3-FurPanama-coffee',1211,1253),(493938320,'5-FurPanama-beige',1211,1305),(493938322,'7-FurPanama-blue',1211,1634),(493938326,'15-FurPanama-cream',1323,2037),(493953813,'19-FurScarf-leo',1177,1222)]
def main():
 db=State();wb=ReadWB(db,'token_2');wb.identity()
 claim=json.loads(base64.urlsafe_b64decode(wb.token.split('.')[1]+'==='))
 assert int(claim['s'])&(1<<3),'Price write scope missing'
 def call(path,method='GET',body=None):
  for attempt in range(4):
   time.sleep(7)
   r=requests.request(method,'https://'+HOST+path,headers={'Authorization':wb.token},json=body,timeout=45)
   if r.status_code!=429 or method!='GET':break
   raw=r.headers.get('Retry-After') or r.headers.get('X-Ratelimit-Retry') or r.headers.get('X-Ratelimit-Reset') or '60'
   try:delay=float(raw)
   except ValueError:delay=60
   if delay>time.time()-86400:delay=max(0,delay-time.time())
   time.sleep(min(180,max(10,delay)+3))
  if not r.ok:raise RuntimeError('Price API HTTP '+str(r.status_code))
  j=r.json();assert not j.get('error'),'WB rejected';return j.get('data',j)
 def prices():
  rows=[]
  for offset in range(0,20000,1000):
   part=call('/api/v2/list/goods/filter?limit=1000&offset='+str(offset))['listGoods'];rows+=part
   if len(part)<1000:return {p['nmID']:p for p in rows}
  raise ValueError('Pagination incomplete')
 e=db.get(ROOT+':execution')
 if e and e['status'] in ('done','uncertain'):return
 if not e:
  fresh=prices();items=[]
  for nm,article,buyer,china in ITEMS:
   p=fresh[nm];assert p['vendorCode'].casefold()==article.casefold() and p['currencyIsoCode4217']=='RUB' and p.get('clubDiscount')==0 and not p['editableSizePrice']
   assert len(p['sizes'])==1 and 0<=p['discount']<100 and china>buyer
   seller=Decimal(str(p['sizes'][0]['discountedPrice']))
   ratios=[Decimal(i)/200 for i in range(1,201) if int((seller*Decimal(i)/200).to_integral_value(rounding=ROUND_FLOOR))==buyer]
   assert len(ratios)==1,'Displayed buyer price no longer reconciles with current seller price'
   ratio=ratios[0];target=china+50;factor=Decimal(100-p['discount'])/100
   newbase=int((Decimal(target)/ratio/factor).to_integral_value(rounding=ROUND_CEILING))
   assert int((newbase*factor*ratio).to_integral_value(rounding=ROUND_FLOOR))==target
   assert newbase>p['sizes'][0]['price']
   items.append(dict(nm=nm,article=article,old=p,buyer_before=buyer,china_buyer=china,target_buyer=target,spp_factor=str(ratio),target_seller=str(newbase*factor),request=dict(nmID=nm,price=newbase,discount=p['discount'])))
  e=dict(status='preflight',items=items,created_at=stamp(),wb_writes=0,telegram_sends=0)
  assert db.put(ROOT+':execution',e,once=True)
 if e['status']=='submitting':
  e['status']='uncertain';db.put(ROOT+':execution',e);return
 if e['status']=='preflight':
  fresh=prices()
  assert all(fresh[x['nm']]==x['old'] for x in e['items']),'Price changed before write'
  for x in e['items']:
   lk='ip_agent:price_write_lock:v1:'+str(x['nm']);prev=db.get(lk)
   assert not prev or prev.get('status') not in ('submitting','submitted','uncertain')
  for x in e['items']:db.put('ip_agent:price_write_lock:v1:'+str(x['nm']),dict(status='submitting',execution=ROOT))
  e['status']='submitting';db.put(ROOT+':execution',e)
  try:
   r=call('/api/v2/upload/task','POST',{'data':[x['request'] for x in e['items']]});assert type(r.get('id'))is int
   e.update(status='submitted',upload_id=r['id'],wb_writes=1);db.put(ROOT+':execution',e)
  except Exception:
   e['status']='uncertain';db.put(ROOT+':execution',e);raise
 if e['status']=='submitted':
  for _ in range(30):
   task=call('/api/v2/history/tasks?uploadID='+str(e['upload_id']))
   if task.get('status') in (3,4,5,6):
    details=call('/api/v2/history/goods/task?uploadID='+str(e['upload_id'])+'&limit=1000&offset=0');fresh=prices()
    for x in e['items']:
     p=fresh[x['nm']];goods=[g for g in details.get('historyGoods',[]) if g['nmID']==x['nm']]
     ok=task['status'] in (3,5) and goods and not any(g.get('errorText') for g in goods) and p['vendorCode'].casefold()==x['article'].casefold() and p['currencyIsoCode4217']=='RUB' and p['discount']==x['request']['discount'] and p.get('clubDiscount')==0 and all(z['price']==x['request']['price'] and Decimal(str(z['discountedPrice']))==Decimal(x['target_seller']) for z in p['sizes'])
     x.update(status='applied' if ok else 'failed',readback=p)
     db.put('ip_agent:price_write_lock:v1:'+str(x['nm']),dict(status='done' if ok else 'uncertain',execution=ROOT))
    e.update(status='done',wb_task=task,completed_at=stamp());db.put(ROOT+':execution',e);print('Eight-item seller readback completed');return
   time.sleep(10)
  db.put(ROOT+':execution',e)
if __name__=='__main__':main()
