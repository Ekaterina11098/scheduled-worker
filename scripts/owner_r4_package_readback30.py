"""Two independent bulk WB reads; reconcile submitted32-item receipts; NO WB writes."""
import os,json,copy,time
from datetime import datetime,timezone
from urllib.parse import urlencode,quote
import requests
from china_package_readback import check
from china_package_proof import reconcile
from china_execution_notice import proven
from china_confirmed_report_recovery import register_campaigns
from china_loss_control import PLAN,digest
ROOT='china_agent:owner_r4_package_readback:2026-11-30:v1'
PID='daily-2026-11-30-owner-r4-drr-0-buttons-937b22dec12b448192e5e14f-5122667182'
EX='china_agent:daily_ad_execution:v2:'+PID
def now():return datetime.now(timezone.utc).isoformat()
class IO:
 def __init__(self):
  self.url=os.environ['SUPABASE_URL'].rstrip('/');self.key=os.environ['SUPABASE_SECRET_KEY'];self.token=os.environ['WB_TOKEN_3'];self.s=requests.Session();self.headers={'apikey':self.key,**({} if (self.key).startswith("sb_secret_") else {"Authorization": "Bearer " + (self.key)})}
 def row(self,k):
  r=self.s.get(self.url+'/rest/v1/telegram_api_cache',headers=self.headers,params={'cache_key':'eq.'+k,'select':'payload,updated_at'},timeout=60);r.raise_for_status();a=r.json();assert len(a)<=1;return a[0]if a else None
 def get(self,k):
  x=self.row(k);return x['payload']if x else None
 def put(self,k,v):
  assert k==EX or k.startswith((ROOT,EX+':verified_campaign:'))or k=='china_agent:verified_campaign_state:v1'
  r=self.s.post(self.url+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(self.headers,Prefer='resolution=merge-duplicates,return=minimal'),json={'cache_key':k,'payload':v,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=60);r.raise_for_status()
 def create(self,k,v):
  assert k.startswith((ROOT,EX+':verified_campaign:'))
  r=self.s.post(self.url+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(self.headers,Prefer='resolution=ignore-duplicates,return=representation'),json={'cache_key':k,'payload':v,'expires_at':'2036-11-30T00:00:00Z'},timeout=60);r.raise_for_status();return bool(r.json())
def run():
 io=IO();row=io.row(EX);e=copy.deepcopy(row['payload']);p=io.get(PLAN+PID)
 assert e['plan_sha256']==p['plan_sha256']==digest(p['items'])and len(p['items'])==len(e['items'])==32
 assert e['status']in ['done','attention']
 proof={'status':'checking','created_at':now(),'read_only':True,'wb_writes':0,'telegram_calls':0,'rounds':[],'execution_key':EX,'original_execution':copy.deepcopy(e),'original_updated_at':row['updated_at']}
 assert io.create(ROOT,proof),'Existing audit, inspect before repeating reads'
 ids=sorted({i['campaign_id']for i in p['items']})
 for n in range(2):
  if n:time.sleep(6)
  # Different order on second bulk request avoids replay of a stale URL cache.
  r=io.s.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',headers={'Authorization':io.token,'Cache-Control':'no-cache'},params={'ids':','.join(map(str,ids if n==0 else list(reversed(ids))))},timeout=60);r.raise_for_status()
  values=r.json()['adverts'];assert {c['id']for c in values}==set(ids)
  current={c['id']:c for c in values};bad,groups=check(p['items'],e['items'],current)
  proof['rounds'].append(dict(campaigns={str(k):v for k,v in current.items()},errors={str(k):v for k,v in bad.items()},observed_at=now()));io.put(ROOT,proof)
  if bad:
   proof.update(status='mismatch',completed_at=now());io.put(ROOT,proof)
   print(json.dumps({'status':'mismatch','errors':bad,'wb_writes':0}));return
 changed=reconcile(p['items'],e['items'],proof['rounds'])
 assert all(proven(i,next(s for s in e['items']if s['id']==i['id']))for i in p['items'])
 e.update(status='done',completed_at=now(),package_readback=dict(status='verified',read_only=True,rounds=proof['rounds'],checked_at=now(),reconciled_item_ids=changed))
 proof.update(status='verified',completed_at=now(),reconciled_ids=changed,result_execution=e);io.put(ROOT,proof)
 # Compare-and-swap: never overwrite an executor that advanced after our read.
 r=io.s.patch(io.url+'/rest/v1/telegram_api_cache',headers=dict(io.headers,Prefer='return=representation'),params={'cache_key':'eq.'+EX,'updated_at':'eq.'+row['updated_at']},json={'payload':e,'updated_at':now()},timeout=60);r.raise_for_status()
 changedrow=r.json();assert len(changedrow)==1,'Executor advanced; verified readback saved, canonical state not overwritten'
 register_campaigns(io,p,e)
 print(json.dumps(dict(status='verified',verified_items=32,reconciled_items=changed,wb_writes=0,telegram_calls=0)))
if __name__=='__main__':run()
