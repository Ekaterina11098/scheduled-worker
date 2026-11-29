"""Owner29Nov recovery of missing morning reports; no marketplace writes."""
import os,json
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import requests
from urllib.parse import urlparse
_native=requests.sessions.Session.request
def _readonly_marketplace(session,method,url,*args,**kw):
 u=urlparse(url);m=method.upper();p=u.path
 if 'wildberries.ru' in (u.hostname or ''):
  if m in ('PUT','PATCH','DELETE'):raise PermissionError('Owner29Nov prohibits marketplace writes')
  if u.hostname=='advert-api.wildberries.ru':
   if m=='GET' and p in ('/adv/v0/start','/adv/v0/pause','/adv/v0/stop'):raise PermissionError('No campaign lifecycle writes')
   if m=='POST' and p not in ('/api/advert/v2/budget','/api/advert/v1/bids/min'):raise PermissionError('No advertising writes')
  if u.hostname=='discounts-prices-api.wildberries.ru' and m!='GET':raise PermissionError('No price writes')
 if u.hostname=='api.moysklad.ru' and m!='GET':raise PermissionError('No stock changes')
 return _native(session,method,url,*args,**kw)
requests.sessions.Session.request=_readonly_marketplace
from china_advertising_state import AdvertisingIO
io=AdvertisingIO();day=str(datetime.now(ZoneInfo('Europe/Moscow')).date())
assert day=='2026-11-29','Dated recovery only'
key='china_agent:advertising_manual_delivery:'+day+':v1'
if (io.get('china_agent:advertising_delivery:'+day+':v1')or{}).get('status')=='delivered':raise SystemExit('Already delivered; no resend')
a=dict(owner_user_id=5122667182,source_channel='codex',report_day=day,authorized=True,expires_at=(datetime.now(timezone.utc)+timedelta(hours=3)).isoformat(),quote='Owner28Nov: tomorrow morning all reports with buttons and additions; Owner29Nov: Нет отчетов')
io.put(key,a)if io.get(key)else io.create(key,a)
os.environ.pop('CHINA_AD_FROZEN_ONLY',None);os.environ.pop('CHINA_AD_PREPARE_ONLY',None)
from china_advertising_daily import run
run()
