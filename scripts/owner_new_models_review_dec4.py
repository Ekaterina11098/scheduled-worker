"""Read-only exact new-model campaign review; no business writes."""
import copy,csv,io,json,os,time,uuid,zipfile,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
ROOT='china_agent:owner_new_models_review:2026-12-04:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope['owner_id']==5122667182 and scope['read_only']and datetime.now(timezone.utc)<datetime.fromisoformat(scope['expires_at'])
 old=c.get(ROOT+':collection')
 if old:print('Existing one-shot collection; inspect rather than regenerate');return
 e=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0,moysklad_writes=0,report_id=str(uuid.uuid4()));assert c.create(ROOT+':collection',e)
 def save():c.put(ROOT+':collection',json.loads(json.dumps(e)))
 validate_identity(c,WB());original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and p.endswith('/telegram_api_cache'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/api/advert/v2/adverts','/adv/v1/promotion/count','/api/advert/v4/fullstats')or m=='POST'and p=='/api/advert/v2/budget')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  report=u.hostname=='seller-analytics-api.wildberries.ru'and(m=='GET'and(p=='/api/v2/nm-report/downloads'or p=='/api/v2/nm-report/downloads/file/'+e['report_id'])or m=='POST'and p=='/api/v2/nm-report/downloads'and kw.get('json',{}).get('id')==e['report_id'])
  assert private or read or report,'Read-only review scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(.8);r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def stage(name,fn):
  try:e['data'][name]=fn()
  except Exception as ex:e['errors'][name]=str(ex)[:250]or type(ex).__name__
  save()
 nids=set(scope['nm_ids'])
 def prices():
  found={}
  for off in range(0,10000,1000):
   rr=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off})['data']['listGoods'];found.update({g['nmID']:g for g in rr if g['nmID']in nids})
   if len(rr)<1000:break
  assert set(found)==nids;return dict(rows=list(found.values()),observed_at=stamp())
 def states():
  count=api('advert-api.wildberries.ru','/adv/v1/promotion/count');ids=sorted({n['advertId']for g in count['adverts']for n in g['advert_list']});rows=[]
  for i in range(0,len(ids),50):rows+=api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']
  wanted=[s for s in rows if any(n['nm_id']in nids for n in s['nm_settings'])]
  return dict(rows=wanted,observed_at=stamp())
 def published():
  chars=sorted({s['sizeID']for g in e['data']['prices']['rows']for s in g['sizes']});out={}
  for wh in(2126188,2373413):out[str(wh)]=dict(raw=api('marketplace-api.wildberries.ru','/api/v3/stocks/'+str(wh),'POST',{'chrtIds':chars}),observed_at=stamp())
  return out
 def ads():
  ids=sorted({s['id']for s in e['data']['campaigns']['rows']if s['status']in(9,11)or s['timestamps'].get('deleted','')[:10]>='2026-12-01'})
  raw=api('advert-api.wildberries.ru','/api/advert/v4/fullstats',params={'advertIds':','.join(map(str,ids)),'beginDate':'2026-12-01','endDate':'2026-12-04'});assert isinstance(raw.get('rows'),list)and all(r['currency']=='CNY'for r in raw['rows']);return dict(data=raw,campaign_ids=ids,observed_at=stamp())
 def economics():
  old=c.get('china_agent:advertising_full_growth:2026-12-04:v1:inputs');prs=[]
  for g in e['data']['prices']['rows']:
   vals={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(vals)==1
   prs.append(dict(nm_id=g['nmID'],article=g['vendorCode'],seller_price=next(iter(vals))))
  result=model_rows(dict(products=old['own'],prices={'rows':prs,'observed_at':e['data']['prices']['observed_at']},stock=e['data']['msk'],fx=old['fx']),c.get('china_agent:new_ad_economics_policy:v1'),c.get('china_agent:expected_profit_delivery_model:v1'))
  result['own']={str(p['nm_id']):p for p in old['own']['rows']if p['nm_id']in nids};return result
 def funnel():
  body=dict(id=e['report_id'],reportType='DETAIL_HISTORY_REPORT',userReportName='Owner new models metrics4Dec',params=dict(nmIDs=sorted(nids),subjectIds=[],brandNames=[],tagIds=[],startDate='2026-12-01',endDate='2026-12-04',timezone='Europe/Moscow',aggregationLevel='day',skipDeletedNm=False))
  e['report_request']=body;e['report_status']='submitting';save()
  result=api('seller-analytics-api.wildberries.ru','/api/v2/nm-report/downloads','POST',body);e['report_status']='requested';e['report_response']=result;save()
  for attempt in range(8):
   time.sleep(20);listed=api('seller-analytics-api.wildberries.ru','/api/v2/nm-report/downloads',params={'filter[downloadIds]':e['report_id']});found=[r for r in listed.get('data',[])if r['id']==e['report_id']]
   if found and found[0]['status']=='SUCCESS':
    r=requests.get('https://seller-analytics-api.wildberries.ru/api/v2/nm-report/downloads/file/'+e['report_id'],headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60));assert r.ok
    z=zipfile.ZipFile(io.BytesIO(r.content));rows=[];headers=[]
    for name in z.namelist():
     if not name.endswith('.csv'):continue
     text=z.read(name).decode('utf-8-sig');dialect=csv.Sniffer().sniff(text[:8000],delimiters=';,\t');reader=csv.DictReader(io.StringIO(text),dialect=dialect);headers=reader.fieldnames;rows.extend(dict(x)for x in reader)
    assert rows and all(int(r['nmID'])in nids and r['currency']=='CNY'for r in rows)
    e['report_status']='complete';return dict(rows=rows,headers=headers,observed_at=stamp(),general_impressions_available=any(h.lower()in('impressions','viewcount','showcount','impressionscount')for h in headers))
   if found and found[0]['status']in('FAILED','FAIL'):raise ValueError('WB report failed')
  raise ValueError('WB report still pending; do not generate again')
 try:
  stage('prices',prices);stage('campaigns',states);stage('published',published)
  articles=[g['vendorCode']for g in e['data']['prices']['rows']]
  stage('msk',lambda:read_stock(articles,'msk'));stage('guangzhou',lambda:read_stock(articles,'guangzhou'));stage('advertising',ads)
  def budgets():
   ids=[s['id']for s in e['data']['campaigns']['rows']if s['status']in(9,11)];return dict(data=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':ids}),observed_at=stamp())
  stage('budgets',budgets);stage('funnel',funnel)
  e.update(status='complete'if not e['errors']else'partial',observed_at=stamp());save();print(json.dumps(dict(status=e['status'],parts=list(e['data']),errors=e['errors'],wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()

