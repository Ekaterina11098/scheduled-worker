"""Dated owner audit; no marketplace changes or Telegram sends."""
import os,json,copy
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
os.environ['CHINA_TELEGRAM_BOT_TOKEN']=''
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
from china_advertising_v2 import http
from china_addition_minimum import read_quote
io=AdvertisingIO();s=io.get('china_agent:advertising_source:2026-11-29:v2');v=s['full_growth_inputs']
selected=[(1473243825,41298169,'search'),(1473243904,41270309,'recommendations'),(1473243823,41270309,'recommendations'),(1473243913,41270309,'recommendations'),(1473243821,41270309,'recommendations')]
states=http(io,'/api/advert/v2/adverts?ids=41298169,41270309')['adverts']
v['campaigns']=[next((n for n in states if n['id']==c['id']),c)for c in v['campaigns']]
labels={r['nm_id']:r['article']for r in v['prices']['rows']};rows=[];counts={}
for nm,cid,zone in selected:
 cp=next(c for c in states if c['id']==cid)
 assert cp['status']==9 and cp['currency']=='CNY' and cp['settings']['placements'][zone]and cp['restrictions']['can_change_nms']
 assert all(n['nm_id']!=nm for n in cp['nm_settings'])
 counts[cid]=counts.get(cid,0)+1
 assert len(cp['nm_settings'])+counts[cid]<=50
 e=v['economics']['rows'][str(nm)]
 assert e['published_stock']>0 and e['stock_free']>0 and e['expected_margin_before_ads_cny']-.08*e['seller_price_cny']>0
 item={'nm_id':nm,'campaign_id':cid,'placement':zone,'subject_id':50}
 q=read_quote(io,v,item);typ='search'if zone=='search'else'recommendation'
 vals=[b['value']for r in q['bids']if r['nm_id']==nm for b in r['bids']if b['currency']=='CNY'and b['type']==typ]
 assert len(vals)==1
 rows.append(dict(item,article=labels[nm],target_minor=vals[0],minimum_quote=q,price_cny=e['seller_price_cny'],stock_free=e['stock_free'],published_stock=e['published_stock'],sample_size=e['sample_size'],expected_before_ads_cny=e['expected_margin_before_ads_cny'],expected_at_drr8_cny=e['expected_margin_before_ads_cny']-.08*e['seller_price_cny'],economics_observed_at=e['price_observed_at'],manual_reconsideration=True,ad_cpa_unknown=True,execution_authorized=False))
out={'status':'quoted_proposals','observed_at':datetime.now(timezone.utc).isoformat(),'rows':rows,'wb_writes':0,'telegram_calls':0}
key='china_agent:owner_addition_proposals29:v1'
io.put(key,out)if io.get(key)else io.create(key,out)
print(json.dumps({'status':out['status'],'proposals':len(rows),'wb_writes':0,'telegram_calls':0}))
