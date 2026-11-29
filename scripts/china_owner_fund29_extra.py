"""Owner-authorized funding only; claim, durable single-submit journal, readback."""
import copy,json,time,math
from datetime import datetime,timezone
import requests
from china_advertising_state import AdvertisingIO
from china_report_buttons import claim
from china_loss_control import PLAN
ROOT='china_agent:owner_fund29_extra:v1'
def now():return datetime.now(timezone.utc).isoformat()
io=AdvertisingIO()
a=io.get(ROOT+':approval')
assert a and a['status']=='approved' and a['owner_id']==5122667182
assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
assert a['no_prices'] and a['no_bids'] and a['no_resume']
ids=sorted(map(int,a['exact_amounts']))
assert set(ids)=={42068228,41055480} and a['exact_amounts']=={'42068228':100,'41055480':200}
old=io.get(ROOT+':execution')
if old:
 assert old['status']=='blocked' and old['wb_writes']==0 and not old['ops'],'Existing writes; reconcile only, do not replay'
 assert io.create(ROOT+':zero-write-checkpoint:'+str(int(time.time())),old)
claim(io,a['parent_plan'],['budgets'],'codex-owner-fund29-extra')
e=dict(status='preflight',created_at=now(),ops={},groups={},wb_writes=0,total_verified_cny=0,approval_key=ROOT+':approval',price_writes=0,bid_writes=0,status_writes=0)
if old:io.put(ROOT+':execution',e)
else:assert io.create(ROOT+':execution',e)
def save():io.put(ROOT+':execution',copy.deepcopy(e))
def req(path,method='GET',body=None):
 bare=path.split('?')[0]
 assert (method=='GET' and bare in ['/api/advert/v2/adverts','/api/advert/v1/config','/adv/v1/balance']) or (method=='POST' and bare=='/api/advert/v2/budget')
 time.sleep(1.2)
 r=requests.request(method,'https://advert-api.wildberries.ru'+path,headers={'Authorization':io.token,'Cache-Control':'no-cache'},json=body,timeout=(10,45),allow_redirects=False)
 r.raise_for_status()
 return r.json() if r.content else {}
def budgets(which):
 rows=req('/api/advert/v2/budget','POST',dict(advertIds=which))['adverts']
 assert {r['advertId']for r in rows}==set(which) and all(r['currency']=='CNY'for r in rows)
 return {r['advertId']:r['total']for r in rows}
def states(which):
 rows=req('/api/advert/v2/adverts?ids='+','.join(map(str,which)))['adverts']
 assert {r['id']for r in rows}==set(which)
 assert all(r['currency']=='CNY' and r['status']==9 for r in rows),'Campaign inactive or wrong currency; do not resume'
 return {r['id']:r for r in rows}
def norm(c):
 d={k:copy.deepcopy(c[k]) for k in ['id','currency','status','bid_type','settings','nm_settings']}
 d['nm_settings']=sorted(d['nm_settings'],key=lambda n:n['nm_id'])
 return d
try:
 before=budgets(ids);campaigns=states(ids);cfg=req('/api/advert/v1/config');wallet=req('/adv/v1/balance')
 assert cfg['currency']=='CNY' and wallet['currency']=='CNY'
 amounts={}
 for cid in ids:
  assert before[cid]<=a['last_observed_balances'][str(cid)]+2,'Funding since reviewed snapshot; reconcile before any deposit'
  amount=a['exact_amounts'][str(cid)]
  assert not amount or amount*100>=cfg['minTopUp']
  amounts[cid]=amount
 available={k:wallet.get(k,0) for k in ['balance','net']};sources={}
 for cid,amt in amounts.items():
  if not amt:continue
  source=0 if available['balance']>=amt else 1 if available['net']>=amt else None
  assert source is not None,'Insufficient advertising account funds'
  available['balance'if source==0 else'net']-=amt;sources[cid]=source
 e.update(budgets_before={str(k):v for k,v in before.items()},amounts={str(k):v for k,v in amounts.items()},campaigns={str(k):v for k,v in campaigns.items()},preflight_at=now(),account_before=wallet);save()
 for cid,amt in amounts.items():
  if not amt:
   e['groups'][str(cid)]=dict(status='covered',amount_cny=0,after_budget=before[cid]);save();continue
  current=states([cid])[cid]
  assert norm(current)==norm(campaigns[cid]),'Concurrent settings change; stop'
  bal=budgets([cid])[cid]
  assert bal<=before[cid]+2,'Concurrent funding detected; stop without duplicate'
  path='/adv/v1/budget/deposit?id='+str(cid);body=dict(sum=amt,type=sources[cid])
  op=dict(status='submitting',method='POST',path=path,body=body,submitted_at=now(),before_budget=bal,amount_cny=amt)
  e['ops'][str(cid)]=op;save()
  try:
   time.sleep(1.2)
   r=requests.request('POST','https://advert-api.wildberries.ru'+path,headers={'Authorization':io.token},json=body,timeout=(10,45),allow_redirects=False)
   r.raise_for_status()
  except Exception:
   op['status']='uncertain';save();raise
  e['wb_writes']+=1;op.update(status='accepted',response=r.json() if r.content else {});save()
  readings=[]
  for attempt in range(5):
   after=budgets([cid])[cid];readings.append(dict(at=now(),total=after))
   if bal+amt-15<=after<=bal+amt+1:
    time.sleep(2);second=budgets([cid])[cid];readings.append(dict(at=now(),total=second))
    if bal+amt-15<=second<=bal+amt+1:break
   time.sleep(2)
  else:raise ValueError('Funding readback uncertain; do not repeat')
  after_state=states([cid])[cid]
  assert norm(after_state)==norm(current),'Campaign settings changed concurrently; funding must not replay'
  op.update(status='verified',verified_at=now(),after_budget=second,readings=readings)
  e['total_verified_cny']+=amt
  e['groups'][str(cid)]=dict(status='verified',amount_cny=amt,before_budget=bal,after_budget=second,before=current,after=after_state,verified_at=now(),steps=dict(funding=copy.deepcopy(op)))
  save()
 e.update(status='verified',verified_at=now(),final_budgets={str(k):v for k,v in budgets(ids).items()},final_campaigns={str(k):v for k,v in states(ids).items()});save()
 # Funding-only verified state receipts; preserve every previous history entry.
 for cid in ids:
  key=ROOT+':campaign:'+str(cid)
  receipt=dict(e['groups'][str(cid)],parent=ROOT+':execution')
  assert io.create(key,receipt)
  reg=io.get('china_agent:verified_campaign_state:v1')or{}
  reg[str(cid)]=key
  io.put('china_agent:verified_campaign_state:v1',reg)
 e['campaign_receipts_registered']=True;save()

except Exception as ex:
 e.update(status='needs_reconciliation' if e['ops'] else 'blocked',error=type(ex).__name__+': '+str(ex)[:300]);save()
print(json.dumps({k:e.get(k)for k in ['status','error','total_verified_cny','wb_writes','campaign_receipts_registered']},ensure_ascii=False))
