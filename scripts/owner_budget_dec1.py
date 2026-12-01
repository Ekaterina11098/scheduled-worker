"""One-off exact owner approved deposits; no bid, membership, price, status or Telegram changes."""
import os,json,time
from datetime import datetime,timezone
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
ROOT='china_agent:owner_budget_dec1:2026-12-01:v1'
SCOPE={(42068228,250),(41298169,700),(41155909,100)}
class NarrowWB(WB):
 def req(self,path,method='GET',body=None,write=False):
  bare=path.split('?')[0]
  if write:
   assert method=='POST' and any(path=='/adv/v1/budget/deposit?id='+str(cid) and body in (dict(sum=amount,type=0),dict(sum=amount,type=1)) for cid,amount in SCOPE),'Write outside owner scope'
  else:
   assert (method,bare) in [('GET','/api/advert/v2/adverts'),('GET','/api/advert/v1/config'),('GET','/adv/v1/balance'),('POST','/api/advert/v2/budget')],'Read outside scope'
  time.sleep(1.4)
  r=requests.request(method,'https://advert-api.wildberries.ru'+path,headers={'Authorization':self.token},json=body,timeout=50)
  if not r.ok:raise RuntimeError('WB HTTP '+str(r.status_code))
  return r.json() if r.content else {}
def get_approval(c):
 a=c.get(ROOT+':approval') or {}
 assert a.get('status')=='approved' and a.get('owner_user_id')==5122667182 and a.get('source_channel')=='codex' and a.get('cabinet')=='token_3' and a.get('execution_authorized') is True,'Owner approval missing'
 assert {(i['campaign_id'],i['amount_cny'])for i in a['items']}==SCOPE and len(a['items'])==3,'Scope mismatch'
 assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at']),'Expired'
 return a
def budgets(w,ids):
 rows=w.req('/api/advert/v2/budget','POST',dict(advertIds=ids))['adverts']
 assert {r['advertId']for r in rows}==set(ids) and all(r['currency']=='CNY' for r in rows),'Budget coverage/currency'
 return {r['advertId']:r['total']for r in rows}
def run():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=get_approval(c)
 prior=c.get(ROOT+':execution')
 if prior:
  if prior.get('status')!='blocked' or prior.get('wb_writes')!=0 or prior.get('steps'):print('Existing execution; no replay');return
  if not c.create(ROOT+':preflight_recovery1',dict(at=stamp(),reason='Normalize integer JSON keys; prior zero writes')):return
  c.create(ROOT+':preflight_original',prior)
 w=NarrowWB();validate_identity(c,w)
 e=dict(status='preflight',approval_key=ROOT+':approval',created_at=stamp(),wb_writes=0,steps={},items=[],price_writes=0,bid_writes=0,status_writes=0,telegram_calls=0)
 if prior:c.put(ROOT+':execution',e)
 else:assert c.create(ROOT+':execution',e),'Concurrent execution'
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 try:
  ids=[i['campaign_id'] for i in a['items']]
  cs=w.campaigns(ids);bb=budgets(w,ids);cfg=w.req('/api/advert/v1/config');wallet=w.req('/adv/v1/balance')
  assert cfg['currency']==wallet['currency']=='CNY'
  e.update(before=cs,budgets_before=bb,account_before=wallet,config=cfg);save()
  policy=c.get('china_agent:budget_owner_policy:v1') or {}
  cash={0:wallet.get('balance',0),1:wallet.get('net',0)};sources={}
  for i in a['items']:
   cid=i['campaign_id'];amount=i['amount_cny'];cp=cs[str(cid)]
   assert str(cid) not in policy.get('do_not_fund',{}),'Owner funding hold'
   assert cp['status']==9 and projection(cp)==projection(a['expected_campaigns'][str(cid)]),'Composition/settings changed'
   assert bb[cid]<=i['balance_before']+2,'Possible intervening funding; no duplicate'
   assert cfg['minTopUp']<=amount*100,'Minimum deposit changed'
   source=0 if cash[0]>=amount else 1 if cash[1]>=amount else None
   assert source is not None,'Insufficient available funds'
   cash[source]-=amount;sources[cid]=source
  e['status']='applying';save()
  for i in a['items']:
   get_approval(c);cid=i['campaign_id'];amount=i['amount_cny']
   cp=w.campaigns([cid])[str(cid)];cash_before=budgets(w,[cid])[cid]
   assert projection(cp)==projection(cs[str(cid)]) and cash_before<=bb[cid]+2,'Concurrent campaign/funding change'
   key=ROOT+':deposit:'+str(cid)
   step=dict(status='submitting',campaign_id=cid,amount_cny=amount,before=cp,before_budget=cash_before,submitted_at=stamp(),request=dict(path='/adv/v1/budget/deposit?id='+str(cid),body=dict(sum=amount,type=sources[cid])))
   assert c.create(key,step),'Existing deposit receipt; never replay'
   e['steps'][str(cid)]=key;e['wb_writes']+=1;save()
   try:
    step['response']=w.req(step['request']['path'],'POST',step['request']['body'],write=True)
    step['status']='accepted';c.put(key,step)
    for n in range(5):
     after_budget=budgets(w,[cid])[cid];step['after_budget']=after_budget
     if cash_before+amount-3<=after_budget<=cash_before+amount:break
     if n<4:time.sleep(3)
    else:raise ValueError('Funding readback uncertain; never repeat deposit')
    after=w.campaigns([cid])[str(cid)]
    assert projection(after)==projection(cp),'Settings changed during funding'
    step.update(status='verified',after=after,verified_at=stamp());c.put(key,step)
    e['items'].append(dict(campaign_id=cid,amount_cny=amount,before_budget=cash_before,after_budget=after_budget,status='verified',receipt_key=key));save()
    registry=c.get('china_agent:verified_campaign_state:v1')or{};registry[str(cid)]=key;c.put('china_agent:verified_campaign_state:v1',registry)
   except Exception as ex:
    step.update(status='uncertain',error=str(ex)if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__);c.put(key,step);raise
  e.update(status='verified',verified_at=stamp(),total_verified_cny=sum(i['amount_cny']for i in e['items']),budgets_after=budgets(w,ids),after=w.campaigns(ids));save()
 except Exception as ex:
  e.update(status='partial_or_uncertain'if e['steps']else'blocked',error=str(ex)if isinstance(ex,(AssertionError,ValueError,RuntimeError))else type(ex).__name__,completed_at=stamp());save()
 print(json.dumps({k:e.get(k)for k in ['status','wb_writes','total_verified_cny','error']}))
if __name__=='__main__':run()
