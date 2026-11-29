"""Dated owner audit; no marketplace changes or Telegram sends."""
import os,json,copy
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
os.environ.pop('CHINA_TELEGRAM_BOT_TOKEN',None)
# Import the existing transport guard without importing its executable entry point.
import requests
from urllib.parse import urlparse
_native=requests.sessions.Session.request
def guarded(session,method,url,*a,**kw):
 u=urlparse(url);m=method.upper()
 if 'api.telegram.org'==(u.hostname or ''):raise PermissionError('Audit: no Telegram')
 if 'wildberries.ru'in(u.hostname or ''):
  if m in ('PUT','PATCH','DELETE'):raise PermissionError('Audit: no WB changes')
  if u.hostname=='advert-api.wildberries.ru':
   if m=='GET'and u.path in('/adv/v0/start','/adv/v0/pause','/adv/v0/stop'):raise PermissionError('Audit: no lifecycle changes')
   if m=='POST'and u.path not in('/api/advert/v2/budget','/api/advert/v1/bids/min'):raise PermissionError('Audit: no advertising changes')
  if u.hostname=='discounts-prices-api.wildberries.ru'and m!='GET':raise PermissionError('Audit: no prices')
 if u.hostname=='api.moysklad.ru'and m!='GET':raise PermissionError('Audit: no stock changes')
 return _native(session,method,url,*a,**kw)
requests.sessions.Session.request=guarded
from china_advertising_state import AdvertisingIO
from china_advertising_v2 import prepare
from china_advertising_directions import campaign_table
assert str(datetime.now(ZoneInfo('Europe/Moscow')).date())=='2026-11-29'
io=AdvertisingIO()
before=io.get('china_agent:advertising_artifacts:2026-11-29:v2')['bundle']
after=campaign_table(prepare(io,'2026-11-29'))
value={'status':'verified_readonly','observed_at':datetime.now(timezone.utc).isoformat(),'before':before,'after':after,'wb_writes':0,'telegram_calls':0}
key='china_agent:owner_recommendations_audit29:v1'
io.put(key,value)if io.get(key)else io.create(key,value)
print(json.dumps({'status':value['status'],'campaigns':len(after['campaigns']),'wb_writes':0,'telegram_calls':0}))
