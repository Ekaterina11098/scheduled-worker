"""Exact 28Nov owner-approved budget and campaign actions. No prices or Telegram."""
import requests,time,copy,json,os
from datetime import datetime,timezone
from china_advertising_state import AdvertisingIO
from china_cloud_cost_control import Cache,WB,validate_identity
ROOT='china_agent:owner_all28:v1'
FUNDS={40933588:1850,40945478:200,41270309:1050,41298169:450,41325622:250,41779660:200,41055480:100}
BIDS={41270309:[(1473243910,46,35)],41967612:[(1473243896,45,32),(1473243918,45,28)]}
EXCLUDE={41332083:[1473243454]}
def now():return datetime.now(timezone.utc).isoformat()
def norm(c,status=True):
 d={k:copy.deepcopy(c[k])for k in['id','currency','bid_type','settings','nm_settings']}
 d['nm_settings']=sorted(d['nm_settings'],key=lambda n:n['nm_id'])
 if status:d['status']=c['status']
 return d
io=AdvertisingIO();a=io.get(ROOT+':approval')
assert a['status']=='approved'and a['owner_id']==5122667182 and a['funds']=={str(k):v for k,v in FUNDS.items()} and a['total_cny']==4100 and a['no_prices']and a['no_telegram']
assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
validate_identity(Cache(),WB())
existing=io.get(ROOT+':execution')
if existing:raise SystemExit('Existing execution journal: reconciliation only; no automatic replay')
e=dict(status='preflight',created_at=now(),ops={},groups={},wb_writes=0,telegram_calls=0,price_writes=0,total_verified_cny=0)
assert io.create(ROOT+':execution',e)
def save():io.put(ROOT+':execution',copy.deepcopy(e))
def req(path,method='GET',body=None):
 bare=path.split('?')[0]
 safe=method=='GET'and bare in['/api/advert/v2/adverts','/api/advert/v1/config','/adv/v1/balance']
 safe=safe or method=='POST'and bare in['/api/advert/v2/budget','/api/advert/v1/bids/min']
 assert safe
 time.sleep(1.2)
 r=requests.request(method,'https://advert-api.wildberries.ru'+path,headers={'Authorization':io.token,'Cache-Control':'no-cache'},json=body,timeout=(10,45));r.raise_for_status()
 return r.json()if r.content else{}
def cs(ids):
 rows=req('/api/advert/v2/adverts?ids='+','.join(map(str,ids)))['adverts']
 assert {r['id']for r in rows}==set(ids)
 return {r['id']:r for r in rows}
def balances(ids):
 rows=req('/api/advert/v2/budget','POST',dict(advertIds=ids))['adverts']
 assert {r['advertId']for r in rows}==set(ids)and all(r['currency']=='CNY'for r in rows)
 return {r['advertId']:r['total']for r in rows}
def write(key,method,path,body=None):
 assert key not in e['ops']
 valid=method=='POST'and any(path=='/adv/v1/budget/deposit?id='+str(cid)and body in[dict(sum=amt,type=0),dict(sum=amt,type=1)]for cid,amt in FUNDS.items())
 valid=valid or method=='GET'and path=='/adv/v0/start?id=41779660'
 valid=valid or method=='PATCH'and path in['/api/advert/v1/bids','/adv/v0/auction/nms']
 assert valid
 e['ops'][key]=dict(status='submitting',method=method,path=path,body=body,submitted_at=now());save()
 try:
  time.sleep(1.2)
  r=requests.request(method,'https://advert-api.wildberries.ru'+path,headers={'Authorization':io.token},json=body,timeout=(10,45),allow_redirects=False);r.raise_for_status()
 except Exception:
  e['ops'][key]['status']='uncertain';save();raise
 e['wb_writes']+=1;e['ops'][key].update(status='accepted',response=r.json()if r.content else{});save()
def verify_campaign(cid,expected):
 for _ in range(8):
  c=cs([cid])[cid]
  if norm(c)==norm(expected):
   time.sleep(2)
   if norm(cs([cid])[cid])==norm(expected):return c
  time.sleep(2)
 raise ValueError('Full campaign readback mismatch: '+str(cid))
def register(cid,before,after,**kw):
 key=ROOT+':campaign:'+str(cid)
 val=dict(status='verified',before=before,after=after,verified_at=now(),parent=ROOT+':execution',**kw)
 assert io.create(key,val)
 reg=io.get('china_agent:verified_campaign_state:v1')or{};reg[str(cid)]=key;io.put('china_agent:verified_campaign_state:v1',reg)
 return key
try:
 ids=sorted(set(FUNDS)|set(BIDS)|set(EXCLUDE));before=cs(ids);cash=balances(list(FUNDS));cfg=req('/api/advert/v1/config');wallet=req('/adv/v1/balance')
 assert cfg['currency']=='CNY'and wallet['currency']=='CNY'
 sources={};available={k:wallet.get(k,0)for k in['balance','net']}
 proposal=io.get('china_agent:owner_reports28:v1:budgets')['data']['adverts'];proposal={r['advertId']:r['total']for r in proposal}
 for cid,amt in FUNDS.items():
  assert cash[cid]<=proposal[cid]+2,'Funding since proposal: '+str(cid)
  assert cfg['minTopUp']<=amt*100
  assert before[cid]['status']in([9,11]if cid==41779660 else[9])
  source=0 if available['balance']>=amt else 1 if available['net']>=amt else None
  assert source is not None,'Insufficient wallet'
  available['balance'if source==0 else'net']-=amt;sources[cid]=source
 for cid,items in BIDS.items():
  c=before[cid];assert c['status']==9 and c['currency']=='CNY'and c['settings']['payment_type']=='cpc'
  zone='recommendations'if cid==41270309 else'search'
  members={n['nm_id']:n for n in c['nm_settings']}
  q=req('/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=[x[0]for x in items],payment_type='cpc',placement_types=['recommendation'if zone=='recommendations'else zone]))
  minima={n['nm_id']:next(b['value']for b in n['bids']if b['type']==('recommendation'if zone=='recommendations'else zone)and b['currency']=='CNY')for n in q['bids']}
  for nm,old,target in items:
   assert members[nm]['bids_kopecks'][zone]in[old,target],'Bid changed since proposal'
   assert minima[nm]<=target and target%cfg['cpcStep']==0,'Bid below fresh minimum'
 for cid,nms in EXCLUDE.items():
  assert before[cid]['status']==9 and before[cid]['restrictions']['can_change_nms']
  assert len(before[cid]['nm_settings'])>len(nms)
 e.update(before={str(k):v for k,v in before.items()},budgets_before={str(k):v for k,v in cash.items()},account_before=wallet);save()
 # All checks completed before first write. Bids and exclusions.
 for cid in sorted(set(BIDS)|set(EXCLUDE)):
  c=cs([cid])[cid];assert norm(c)==norm(before[cid]),'Concurrent campaign change'
  expected=copy.deepcopy(c);zone='recommendations'if cid==41270309 else'search'
  items=BIDS.get(cid,[])
  changes=[]
  for nm,old,target in items:
   member=next(n for n in expected['nm_settings']if n['nm_id']==nm)
   if member['bids_kopecks'][zone]!=target:changes.append(dict(nm_id=nm,bid_kopecks=target,placement=zone));member['bids_kopecks'][zone]=target
  if changes:write(str(cid)+':bids','PATCH','/api/advert/v1/bids',dict(bids=[dict(advert_id=cid,nm_bids=changes)]))
  delete=[nm for nm in EXCLUDE.get(cid,[])if any(n['nm_id']==nm for n in c['nm_settings'])]
  if delete:
   expected['nm_settings']=[n for n in expected['nm_settings']if n['nm_id']not in delete]
   write(str(cid)+':exclude','PATCH','/adv/v0/auction/nms',dict(nms=[dict(advert_id=cid,nms=dict(add=[],delete=delete))]))
  after=verify_campaign(cid,expected);e['groups'][str(cid)]=dict(status='verified',receipt=register(cid,c,after));save()
  for nm,old,target in items:
   if next(n for n in c['nm_settings']if n['nm_id']==nm)['bids_kopecks'][zone]!=target:io.create('china_agent:experience:v1:ownerall28-'+str(cid)+'-'+str(nm),dict(status='verified',started_at=now(),execution_key=ROOT+':execution',action=dict(kind='bid_change',campaign_id=cid,nm_ids=[nm],before=old/100,after=target/100)))
  for nm in delete:io.create('china_agent:experience:v1:ownerall28-'+str(cid)+'-'+str(nm),dict(status='verified',started_at=now(),execution_key=ROOT+':execution',action=dict(kind='exclusion',campaign_id=cid,nm_ids=[nm])))
 for cid,amt in FUNDS.items():
  c=cs([cid])[cid];expected=copy.deepcopy(c)
  # A bid-adjusted campaign is compared with its newly verified state.
  reference=(io.get(ROOT+':campaign:'+str(cid))or{}).get('after',before[cid])
  assert norm(c)==norm(reference),'Concurrent campaign change before funding'
  bal=balances([cid])[cid];assert bal<=cash[cid]+2,'Concurrent funding'
  write(str(cid)+':fund','POST','/adv/v1/budget/deposit?id='+str(cid),dict(sum=amt,type=sources[cid]))
  response=e['ops'][str(cid)+':fund']['response']
  afterbal=balances([cid])[cid]
  assert bal+amt-10<=afterbal<=bal+amt,'Funding result uncertain; do not repeat'
  e['ops'][str(cid)+':fund'].update(status='verified',before_budget=bal,after_budget=afterbal,amount_cny=amt);e['total_verified_cny']+=amt;save()
  if cid==41779660:
   current=cs([cid])[cid];assert norm(current,False)==norm(c,False)
   if current['status']==11:write(str(cid)+':start','GET','/adv/v0/start?id='+str(cid))
   expected['status']=9
  after=verify_campaign(cid,expected)
  if cid not in BIDS:register(cid,c,after,amount_cny=amt,after_budget=afterbal)
  e['groups'].setdefault(str(cid),{}).update(status='verified',amount_cny=amt,after_budget=afterbal);save()
 e.update(status='verified',verified_at=now(),final_budgets={str(k):v for k,v in balances(list(FUNDS)).items()});save()
except Exception as ex:
 e.update(status='needs_reconciliation'if e['ops']else'blocked',error=type(ex).__name__+': '+str(ex)[:350]);save()
print(json.dumps({k:e.get(k)for k in['status','error','total_verified_cny','wb_writes','groups']}))
