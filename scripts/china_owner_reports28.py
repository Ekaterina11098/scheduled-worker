import requests,time
from datetime import datetime,timezone
from china_advertising_state import AdvertisingIO
io=AdvertisingIO();ROOT='china_agent:owner_reports28:v1';h={'Authorization':io.token,'Cache-Control':'no-cache'}
def stamp():return datetime.now(timezone.utc).isoformat()
def save(k,p):
 if io.get(ROOT+':'+k):return
 io.create(ROOT+':'+k,p)
cached=io.get('china_agent:hourly_sales_api:v1:snapshot:2026-11-28T21:MSK')['advertising']
ids=cached['requested_ids']
if not io.get(ROOT+':campaigns'):
 r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',headers=h,params={'ids':','.join(map(str,ids))},timeout=60)
 save('campaigns',dict(status=r.status_code,data=r.json()if r.ok else None,observed_at=stamp()))
cs=io.get(ROOT+':campaigns')['data']['adverts'];live=[c['id']for c in cs if c['status']in[9,11]]
if not io.get(ROOT+':budgets'):
 r=requests.post('https://advert-api.wildberries.ru/api/advert/v2/budget',headers=h,json={'advertIds':live},timeout=60)
 save('budgets',dict(status=r.status_code,data=r.json()if r.ok else None,observed_at=stamp()))
if not io.get(ROOT+':stats'):
 r=requests.get('https://advert-api.wildberries.ru/adv/v3/fullstats',headers=h,params={'ids':','.join(map(str,ids)),'beginDate':'2026-11-25','endDate':'2026-11-28'},timeout=90)
 save('stats',dict(status=r.status_code,data=r.json()if r.ok else None,observed_at=stamp()))
print('Readonly budget and advertising reports snapshot saved; no sends or writes')
