"""Bounded owner-confirmed promotion prices; private inputs and receipts, no scheduled work."""
import os,json,time,hashlib,copy
from decimal import Decimal
from datetime import datetime,timezone
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp

def digest(v):
 return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def exact_plan(s,g):
 if g.get('nmID')!=s['nm'] or g.get('vendorCode')!=s['article'] or g.get('currencyIsoCode4217')!='CNY' or g.get('editableSizePrice') is not False:raise ValueError('Price identity/currency/size mismatch')
 z=g.get('sizes',[])
 if not z or len({str(x['price']) for x in z})!=1 or len({str(x['discountedPrice']) for x in z})!=1:raise ValueError('Ambiguous size prices')
 current=Decimal(str(z[0]['discountedPrice']));target=Decimal(str(s['target']))
 if current==target:return None
 if target>current:raise ValueError('No price increases authorized')
 if current!=Decimal(str(s['current'])) or Decimal(str(z[0]['price']))!=Decimal(str(s['base'])) or g.get('discount')!=s['discount']:raise ValueError('Price changed since approved table')
 if target<current*Decimal('.95'):raise ValueError('Cut exceeds five percent')
 discount=g['discount'];base=target*100/(100-discount)
 if base!=base.to_integral_value():discount=50;base=target*2
 if base!=base.to_integral_value() or not 1<=base<=100000000 or base*(100-discount)/100!=target:raise ValueError('Exact price unavailable')
 return dict(nmID=s['nm'],price=int(base),discount=discount)

def main():
 if os.environ.get('GITHUB_REPOSITORY')!='Ekaterina11098/scheduled-worker' or os.environ.get('GITHUB_REF')!='refs/heads/main':raise ValueError('Wrong repository/ref')
 root=os.environ['OWNER_PROMO_ROOT'];c=Cache();w=WB();a=c.get(root+':approval')
 if not a or a.get('status')!='approved' or a.get('actor_user_id')!=5122667182 or a.get('cabinet')!='token_3' or not a.get('execution_authorized'):raise ValueError('Explicit owner approval missing')
 if datetime.now(timezone.utc)>=datetime.fromisoformat(a['expires_at']):raise ValueError('Approval expired')
 ss=a['selections']
 if digest(ss)!=os.environ['OWNER_PROMO_SHA256'] or len(ss)!=int(os.environ['OWNER_PROMO_COUNT']) or len({s['nm'] for s in ss})!=len(ss) or any(s['article'].startswith('156-') for s in ss):raise ValueError('Exact scope mismatch')
 validate_identity(c,w)
 if c.get(root+':execution'):
  print(json.dumps(dict(status='existing_execution_no_replay')));return
 if not c.create(root+':lease',dict(started_at=stamp(),owner_root=root)):raise ValueError('Existing execution lease')
 e=dict(status='preflight',approval_key=root+':approval',created_at=stamp(),items=[],wb_writes=0,telegram_calls=0)
 c.create(root+':execution',e)
 def save():c.put(root+':execution',e)
 def api(host,path,method='GET',body=None,params=None):
  if host not in ['discounts-prices-api','dp-calendar-api']:raise ValueError('Forbidden host')
  if method!='GET':
   allowed=(host=='discounts-prices-api' and path=='/api/v2/upload/task') or (host=='dp-calendar-api' and path=='/api/v1/calendar/promotions/upload')
   if method!='POST' or not allowed:raise ValueError('Forbidden mutation')
  time.sleep(1.1)
  r=requests.request(method,'https://'+host+'.wildberries.ru'+path,headers={'Authorization':w.token},json=body,params=params,timeout=45)
  if not r.ok:raise RuntimeError('WB '+host+' HTTP '+str(r.status_code)+' retry_after='+str(r.headers.get('Retry-After','')))
  j=r.json()
  if j.get('error'):raise RuntimeError('WB rejected operation')
  return j.get('data',j)
 def catalog():
  out={}
  for offset in range(0,10000,1000):
   rows=api('discounts-prices-api','/api/v2/list/goods/filter',params=dict(limit=1000,offset=offset)).get('listGoods')
   if not isinstance(rows,list):raise ValueError('Catalog coverage unknown')
   for g in rows:
    if str(g['nmID']) in out:raise ValueError('Duplicate price identity')
    out[str(g['nmID'])]=g
   if len(rows)<1000:return out
  raise ValueError('Catalog truncated')
 def manual_rows(pid,participating):
  out=[]
  for offset in range(0,10000,1000):
   rows=api('dp-calendar-api','/api/v1/calendar/promotions/nomenclatures',params=dict(promotionID=pid,inAction=str(participating).lower(),limit=1000,offset=offset)).get('nomenclatures')
   if not isinstance(rows,list):raise ValueError('Promo coverage unknown')
   out+=rows
   if len(rows)<1000:return out
  raise ValueError('Promo listing truncated')
 try:
  before=catalog();e['before']=before;e['price_observed_at']=stamp();save()
  e['promotion_details']=api('dp-calendar-api','/api/v1/calendar/promotions/details',params=[('promotionIDs',p) for p in sorted({s['promotion'] for s in ss})])
  promotions={p['id']:p for p in e['promotion_details'].get('promotions',[])}
  for s in ss:
   p=promotions.get(s['promotion'])
   if not p or not p.get('startDateTime') or not p.get('endDateTime') or not datetime.fromisoformat(p['startDateTime'].replace('Z','+00:00'))<=datetime.now(timezone.utc)<datetime.fromisoformat(p['endDateTime'].replace('Z','+00:00')):raise ValueError('Selected promotion inactive or missing')
   expected='regular' if s.get('manual') else 'auto'
   if p.get('type')!=expected:raise ValueError('Promotion type changed')
   g=before[str(s['nm'])];request=exact_plan(s,g)
   prior=c.get('china_agent:price_write_lock:v1:'+str(s['nm'])) or {}
   if prior.get('status') in ['submitting','submitted','uncertain']:raise ValueError('Unresolved prior SKU price write')
   e['items'].append(dict(selection=s,request=request,status='ready' if request else 'already_at_target',before=g))
  for s in ss:
   if not s.get('manual'):continue
   rows=manual_rows(s['promotion'],False)+manual_rows(s['promotion'],True)
   found=[r for r in rows if r.get('id')==s['nm']]
   if len(found)!=1 or found[0].get('currencyCode')!='CNY' or Decimal(str(found[0]['planPrice']))<Decimal(str(s['target'])):raise ValueError('Manual promo eligibility/price changed')
   e['manual_before']=found[0]
  e['preflight_at']=stamp();save()
  body={'data':[x['request'] for x in e['items'] if x['request']]}
  if body['data']:
   for x in e['items']:
    if x['request']:c.put('china_agent:price_write_lock:v1:'+str(x['selection']['nm']),dict(execution=root+':execution',status='submitting',created_at=stamp()))
   e.update(status='submitting',price_request=body,submitted_at=stamp());save()
   try:
    r=api('discounts-prices-api','/api/v2/upload/task','POST',body)
    if type(r.get('id')) is not int:raise RuntimeError('No price upload receipt')
    e.update(status='submitted',price_upload=r,upload_id=r['id'],wb_writes=1);save()
   except Exception:
    e.update(status='uncertain',reason='Price upload result uncertain; no replay');save();raise
   for attempt in range(10):
    state=api('discounts-prices-api','/api/v2/history/tasks',params=dict(uploadID=e['upload_id']))
    e['price_upload_state']=state;save()
    if state.get('uploadID')!=e['upload_id']:raise ValueError('Upload identity mismatch')
    if state.get('status') in [3,4,5,6]:break
    time.sleep(10)
   if state.get('status') not in [3,5]:raise RuntimeError('Price upload not successful')
   e['price_upload_goods']=api('discounts-prices-api','/api/v2/history/goods/task',params=dict(uploadID=e['upload_id'],limit=1000,offset=0));save()
  after=catalog()
  for x in e['items']:
   s=x['selection'];g=after[str(s['nm'])]
   good=g.get('vendorCode')==s['article'] and g.get('currencyIsoCode4217')=='CNY' and g.get('clubDiscount')==x['before'].get('clubDiscount') and g.get('sizes') and all(Decimal(str(z['discountedPrice']))==Decimal(str(s['target'])) for z in g['sizes'])
   x['readback']=g;x['status']='applied' if good else 'unverified'
   if x['request']:c.put('china_agent:price_write_lock:v1:'+str(s['nm']),dict(execution=root+':execution',status='done' if good else 'uncertain',upload_id=e.get('upload_id'),readback=g))
  e['prices_verified']=sum(x['status']=='applied' for x in e['items'])
  e['verified_at']=stamp();e['status']='prices_verified' if e['prices_verified']==len(ss) else 'partial';save()
  c.put('china_agent:prices:v1',dict(cabinet='token_3',observed_at=stamp(),rows=list(after.values()),source='owner_promotion_price_verified_readback',execution_key=root+':execution'))
  c.put('china_agent:price_execution:v1:'+root,dict(status='done' if e['prices_verified']==len(ss) else 'uncertain',approval_key=root+':approval',created_at=e['created_at'],completed_at=stamp(),items=e['items'],upload_id=e.get('upload_id'),source='owner_confirmed_promotion'))
  if e['prices_verified']!=len(ss):raise RuntimeError('Price verification incomplete')
  excluded=[g for g in before.values() if g.get('vendorCode','').startswith('156-')]
  if len(excluded)!=1 or after.get(str(excluded[0]['nmID']))!=excluded[0]:raise ValueError('Excluded SKU state changed')
  e['excluded156_unchanged']=True;save()
  for s in ss:
   if not s.get('manual'):continue
   if not e['manual_before'].get('inAction'):
    request=dict(data=dict(promotionID=s['promotion'],uploadNow=False,nomenclatures=[s['nm']]))
    e.update(status='promo_submitting',promo_request=request);save()
    try:
     e['promo_upload']=api('dp-calendar-api','/api/v1/calendar/promotions/upload','POST',request);e['wb_writes']+=1;e['status']='promo_submitted';save()
    except Exception:
     e.update(status='promo_uncertain',reason='Enrollment result uncertain; no replay');save();raise
   for attempt in range(5):
    rows=manual_rows(s['promotion'],True);found=[r for r in rows if r.get('id')==s['nm']]
    if len(found)==1 and found[0].get('inAction') is True:e['manual_verified']=found[0];break
    time.sleep(10)
  e.update(status='prices_verified_promo_ui_pending',completed_at=stamp(),auto_participation_requires_ui_verification=True);save()
  print(json.dumps(dict(status=e['status'],prices_verified=e['prices_verified'],manual_verified=bool(e.get('manual_verified')),excluded156_unchanged=e.get('excluded156_unchanged'),wb_writes=e['wb_writes'])))
 except Exception as ex:
  e['error']=str(ex) if isinstance(ex,(RuntimeError,ValueError,KeyError)) else type(ex).__name__;e['failed_at']=stamp()
  if e['status']=='preflight':e['status']='blocked_before_write'
  save()
  print(json.dumps(dict(status=e['status'],error=e['error'],prices_verified=e.get('prices_verified',0),wb_writes=e.get('wb_writes',0))))
  raise SystemExit(1)
if __name__=='__main__':main()
