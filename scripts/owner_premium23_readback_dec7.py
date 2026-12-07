"""Read-only marketplace reconciliation of a dated owner price package; no WB writes."""
import os,json,time,copy
from decimal import Decimal as D
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp,validate_identity,WB
from china_price_apply import IO
ROOT='china_agent:owner_premium23:2026-12-07:v1'
def main():
 c=Cache();a=c.get(ROOT+':approval');e=c.get(ROOT+':execution');assert a and e and e['status']=='needs_readback'
 original=requests.sessions.Session.request
 def guard(s,m,u,*args,**kw):
  p=urlparse(u)
  ok=(p.hostname==urlparse(os.environ['SUPABASE_URL']).hostname and p.path.startswith('/rest/v1/') and m.upper()in('GET','POST','PATCH'))or(p.hostname=='discounts-prices-api.wildberries.ru' and m.upper()=='GET' and p.path in('/ping','/api/v2/list/goods/filter'))
  assert ok,'Read-only reconciliation';return original(s,m,u,*args,**kw)
 requests.sessions.Session.request=guard
 try:
  os.environ.setdefault('CHINA_TELEGRAM_BOT_TOKEN','');io=IO();io.capability()
  ids=[i['nm_id']for i in a['items']]+a['excluded_nm_ids']
  first=io.prices(ids);time.sleep(3);second=io.prices(ids)
  rows=[]
  for it in a['items']:
   n=str(it['nm_id']);p=second[n]
   assert p['vendorCode']==it['article'] and p['discount']==it['seller_discount'] and p.get('clubDiscount')==e['before'][n].get('clubDiscount')
   matches=lambda z:all(D(str(s['discountedPrice']))==D(it['target_cny']) and D(str(s['price']))==D(it['base_cny'])for s in z['sizes'])
   rows.append(dict(nm_id=n,article=it['article'],at_target=matches(first[n])and matches(p),observed=p['sizes'][0]['discountedPrice']))
  excluded=all(first[str(n)]==e['before'][str(n)]and second[str(n)]==e['before'][str(n)]for n in a['excluded_nm_ids'])
  result=dict(status='verified'if all(r['at_target']for r in rows)and excluded else'not_at_target',observed_at=stamp(),rows=rows,first=first,second=second,excluded_unchanged=excluded,wb_writes=0,telegram_calls=0)
  c.create(ROOT+':readback1',result)
  print(json.dumps(dict(status=result['status'],at_target=sum(r['at_target']for r in rows),total=len(rows),excluded_unchanged=excluded,wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
