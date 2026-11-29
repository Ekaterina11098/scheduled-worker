"""Owner29Nov: remove only603 from42068228; no Telegram/price/bid/funding writes."""
import copy,json,os,time,uuid
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
CID=42068228;NM=1473245513;ROOT='china_agent:owner_exclude603_228_29:v1'
BODY={'nms':[{'advert_id':CID,'nms':{'add':[],'delete':[NM]}}]}
def now():return datetime.now(timezone.utc).isoformat()
def norm(v):
 out=copy.deepcopy(v);out.get('timestamps',{}).pop('updated',None)
 out['nm_settings']=sorted(out['nm_settings'],key=lambda n:n['nm_id'])
 return out
def permitted(method,url,body=None):
 u=urlparse(url);path=u.path
 if u.hostname=='advert-api.wildberries.ru':
  return (method=='GET'and path in('/api/advert/v2/adverts','/adv/v3/fullstats'))or(method=='POST'and path=='/api/advert/v2/budget'and body=={'advertIds':[CID]})or(method=='POST'and path=='/api/advert/v1/bids/min'and body=={'advert_id':CID,'nm_ids':[NM],'payment_type':'cpc','placement_types':['search']})or(method=='PATCH'and path=='/adv/v0/auction/nms'and body==BODY)
 if u.hostname=='discounts-prices-api.wildberries.ru':return method=='GET'and path=='/api/v2/list/goods/filter'
 return u.hostname=='abxgjoqlddhtcmjcjwxw.supabase.co'and path=='/rest/v1/telegram_api_cache'and method in('GET','POST','PATCH')
class IO:
 def __init__(self):
  self.sb=os.environ['SUPABASE_URL'].rstrip('/');assert self.sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
  self.secret=os.environ['SUPABASE_SECRET_KEY'];self.token=os.environ['WB_TOKEN_3'];self.session=requests.Session()
 def req(self,method,url,body=None,params=None,prefer=None):
  if not permitted(method,url,body):raise ValueError('Outside exact owner permission')
  isdb=url.startswith(self.sb+'/');token=self.secret if isdb else self.token
  headers={'Authorization':('Bearer 'if isdb else'')+token,'Cache-Control':'no-cache'}
  if isdb:headers.update(apikey=token,Prefer=prefer or'return=representation')
  # Marketplace PATCH is submitted once. Readbacks reconcile uncertain results.
  response=self.session.request(method,url,headers=headers,json=body,params=params,timeout=(10,60))
  if not response.ok:raise RuntimeError(method+' '+urlparse(url).path+' HTTP '+str(response.status_code))
  return response.json()if response.content else None
 def get(self,key):
  rows=self.req('GET',self.sb+'/rest/v1/telegram_api_cache',params={'cache_key':'eq.'+key,'select':'payload'})
  assert len(rows)<=1;return rows[0]['payload']if rows else None
 def create(self,key,p):
  try:return bool(self.req('POST',self.sb+'/rest/v1/telegram_api_cache',{'cache_key':key,'payload':p,'updated_at':now(),'expires_at':'2036-11-29T00:00:00Z'},params={'on_conflict':'cache_key'},prefer='resolution=ignore-duplicates,return=representation'))
  except Exception:
   if self.get(key)==p:return True
   raise
 def put(self,key,p):
  for attempt in range(3):
   try:
    self.req('PATCH',self.sb+'/rest/v1/telegram_api_cache',{'payload':p,'updated_at':now()},params={'cache_key':'eq.'+key},prefer='return=minimal')
    if self.get(key)!=p:raise RuntimeError('State readback mismatch')
    return
   except Exception:
    if self.get(key)==p:return
    if attempt==2:raise
    time.sleep(2)
 def campaign(self):
  rows=self.req('GET','https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':str(CID)})['adverts']
  assert len(rows)==1 and rows[0]['id']==CID;return rows[0]
def run():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 io=IO();a=io.get(ROOT+':approval')
 assert a and a['status']=='approved'and a['owner_id']==5122667182 and a['campaign_id']==CID and a['nm_ids']==[NM] and a['telegram_sends_allowed']is False
 e=io.get(ROOT+':execution')
 if e and e.get('status')=='verified':
  live=io.campaign();assert NM not in[n['nm_id']for n in live['nm_settings']]
  print(json.dumps({'status':'verified_already_done','wb_writes':0}));return
 if e:
  # Never repeat any existing uncertain/submitting operation.
  if not e.get('operation')or not e.get('expected'):raise RuntimeError('Existing execution requires reconciliation; no replay')
 else:
  e=dict(status='preflight',created_at=now(),claim_nonce=str(uuid.uuid4()),wb_writes=0,wb_write_attempts=0,price_writes=0,bid_writes=0,funding_calls=0,telegram_calls=0,approval_key=ROOT+':approval')
  if not io.create(ROOT+':execution',e):raise RuntimeError('Concurrent owner execution; no replay')
  before=io.campaign();assert before['currency']=='CNY'and before['status']in(9,11)and before['settings']['placements']['search']and before['settings']['payment_type']=='cpc'
  assert len({n['nm_id']for n in before['nm_settings']})==len(before['nm_settings'])
  present=NM in[n['nm_id']for n in before['nm_settings']]
  expected=copy.deepcopy(before);expected['nm_settings']=[n for n in expected['nm_settings']if n['nm_id']!=NM]
  assert expected['nm_settings'];e.update(before=before,expected=expected,already_absent=not present)
  io.put(ROOT+':execution',e)
  if present:
   assert before['restrictions']['can_change_nms']
   prices=io.req('GET','https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',params={'limit':100,'offset':0,'filterNmID':NM})['data']['listGoods']
   assert len(prices)==1 and prices[0]['nmID']==NM and prices[0]['currencyIsoCode4217']=='CNY'
   actual={float(s['discountedPrice'])for s in prices[0]['sizes']}
   assert actual=={float(a['expected_price_cny'])},'Price changed after proposal; do not execute stale decision'
   quote=io.req('POST','https://advert-api.wildberries.ru/api/advert/v1/bids/min',{'advert_id':CID,'nm_ids':[NM],'payment_type':'cpc','placement_types':['search']})
   values=[v['value']for row in quote.get('bids',[])if row.get('nm_id')==NM for v in row['bids']if v.get('type')=='search'and v.get('currency')=='CNY']
   assert len(values)==1
   member=next(n for n in before['nm_settings']if n['nm_id']==NM)
   assert member['bids_kopecks']['search']<=values[0],'Cheaper valid bid now available; re-review before exclusion'
   stats=io.req('GET','https://advert-api.wildberries.ru/adv/v3/fullstats',params={'ids':str(CID),'beginDate':'2026-11-27','endDate':'2026-11-28'})
   assert len(stats)==1 and stats[0]['advertId']==CID
   days=stats[0]['days'];assert {d['date'][:10]for d in days}=={'2026-11-27','2026-11-28'}
   rows=[n for d in days for app in d.get('apps',[])for n in app.get('nms',[])if n['nmId']==NM]
   evidence={'spend':sum(n['sum']for n in rows),'clicks':sum(n['clicks']for n in rows),'orders':sum(n['orders']for n in rows)}
   assert evidence['orders']==0 and evidence['clicks']>=100 and evidence['spend']>=a['expected_price_cny']*.05,'Completed-day evidence changed'
   budget=io.req('POST','https://advert-api.wildberries.ru/api/advert/v2/budget',{'advertIds':[CID]})
   e.update(preflight_at=now(),preflight_price=prices[0],minimum_quote=quote,completed_evidence=evidence,budget_before=budget);io.put(ROOT+':execution',e)
   assert norm(io.campaign())==norm(before),'Concurrent change; stop without write'
   e['operation']={'status':'submitting','method':'PATCH','path':'/adv/v0/auction/nms','body':BODY,'submitted_at':now()};e['wb_write_attempts']=1;io.put(ROOT+':execution',e)
   try:
    io.req('PATCH','https://advert-api.wildberries.ru/adv/v0/auction/nms',BODY)
    e['operation']['status']='accepted';e['wb_writes']=1
   except Exception as exc:e['operation'].update(status='uncertain',error=type(exc).__name__)
   io.put(ROOT+':execution',e)
 for attempt in range(10):
  after=io.campaign()
  if norm(after)==norm(e['expected']):
   time.sleep(2);confirmed=io.campaign()
   if norm(confirmed)==norm(e['expected']):break
  time.sleep(3)
 else:
  e.update(status='needs_reconciliation',last_readback=after);io.put(ROOT+':execution',e);raise RuntimeError('WB exact readback differs; no replay or rollback')
 e.update(status='verified',after=confirmed,verified_at=now());io.put(ROOT+':execution',e)
 child=ROOT+':campaign:'+str(CID)
 receipt=dict(status='verified',before=e['before'],after=e['after'],verified_at=e['verified_at'],parent=ROOT+':execution',already_absent=e.get('already_absent',False))
 if not io.create(child,receipt):assert io.get(child)==receipt
 registry=io.get('china_agent:verified_campaign_state:v1')or{};registry[str(CID)]=child
 if io.get('china_agent:verified_campaign_state:v1')is None:io.create('china_agent:verified_campaign_state:v1',registry)
 else:io.put('china_agent:verified_campaign_state:v1',registry)
 if not e.get('already_absent'):
  io.create('china_agent:experience:v1:exclude603-228-29',dict(status='verified',started_at=e['verified_at'],execution_key=ROOT+':execution',action=dict(kind='exclusion',nm_ids=[NM],campaign_id=CID)))
 print(json.dumps({'status':e['status'],'campaign_id':CID,'nm_id':NM,'before_count':len(e['before']['nm_settings']),'after_count':len(e['after']['nm_settings']),'wb_write_attempts':e['wb_write_attempts'],'wb_writes':e['wb_writes'],'already_absent':e.get('already_absent'),'price_writes':0,'bid_writes':0,'funding_calls':0,'telegram_calls':0}))
if __name__=='__main__':run()

