"""Set exact owner approved replacement price once, verify live WB."""
import os,time,json,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_539_replacement:2026-12-02:v1'
def main():
 c=Cache();a=c.get(ROOT+':price-approval');assert a['owner_id']==5122667182 and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 validate_identity(c,WB());e=c.get(ROOT+':execution');assert e['new_nm']==a['nm'] and c.get(ROOT+':step:create')['status']=='verified'
 key=ROOT+':step:price';assert not c.get(key),'Never repeat price task'
 token=os.environ['WB_TOKEN_3'];saved=requests.sessions.Session.request;permit=False
 def guard(s,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();ok=url.startswith(c.url)and m in('GET','POST','PATCH') or u.hostname=='content-api.wildberries.ru'and m=='POST'and u.path=='/content/v2/get/cards/list' or u.hostname=='discounts-prices-api.wildberries.ru'and(m=='GET'and u.path=='/api/v2/list/goods/filter'or permit and m=='POST'and u.path=='/api/v2/upload/task'and kw.get('json')==dict(data=[dict(nmID=a['nm'],price=a['price'],discount=a['discount'])]))
  assert ok,'Exact single replacement price scope';return saved(s,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':token},json=dict(settings=dict(cursor=dict(limit=100),filter=dict(textSearch=a['article'],withPhoto=-1))),timeout=55);r.raise_for_status()
 c.put(ROOT+':price-card-preflight',dict(at=stamp(),response=r.json()));cards=[x for x in r.json()['cards']if x['nmID']==a['nm']];assert len(cards)==1 and cards[0]['vendorCode']==a['article'] and {b for z in cards[0]['sizes']for b in z['skus']}=={a['barcode']}
 def prices():
  rr=requests.get('https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',headers={'Authorization':token},params=dict(limit=1000,offset=0,filterNmID=a['nm']),timeout=55);rr.raise_for_status();return [x for x in rr.json()['data']['listGoods']if x['nmID']==a['nm']]
 before=prices();assert len(before)<=1
 if before:assert before[0]['vendorCode']==a['article']and before[0]['currencyIsoCode4217']=='CNY'
 st=dict(status='submitting',before=before,request=dict(data=[dict(nmID=a['nm'],price=a['price'],discount=a['discount'])]),submitted_at=stamp());assert c.create(key,st)
 try:
  permit=True;r=requests.post('https://discounts-prices-api.wildberries.ru/api/v2/upload/task',headers={'Authorization':token},json=st['request'],timeout=60);permit=False
  j=r.json();st.update(status='accepted'if r.ok and not j.get('error')else'rejected',http_status=r.status_code,response=j);c.put(key,st);assert st['status']=='accepted'
  for _ in range(50):
   time.sleep(6);after=prices()
   if len(after)==1 and after[0]['currencyIsoCode4217']=='CNY'and after[0]['discount']==a['discount']and all(z['price']==a['price']and z['discountedPrice']==a['target']for z in after[0]['sizes']):
    st.update(status='verified',after=after,verified_at=stamp());c.put(key,st);print(json.dumps(dict(status='verified',price=a['price'],discount=a['discount'],target=a['target'])));return
  st['status']='readback_pending';c.put(key,st)
 except Exception as ex:
  st.update(reason=str(ex)[:300]);c.put(key,st);raise
if __name__=='__main__':main()
