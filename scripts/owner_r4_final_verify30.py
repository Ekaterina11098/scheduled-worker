"""Final all39 target readback plus exact existing ad completion notice; no WB mutation."""
import os,json,copy
from datetime import datetime,timezone
import requests
from china_loss_execute import IO
from china_loss_control import PLAN,APPROVAL,digest
from china_execution_notice import proven,deliver_result
ROOT='china_agent:owner_r4_final_verify:2026-11-30:v1'
AP='daily-2026-11-30-owner-r4-drr-0-buttons-937b22dec12b448192e5e14f-5122667182'
BP='daily-2026-11-30-owner-r4-budgets-0-buttons-36a3989ba54e22d9abc31d79-5122667182'
def run():
 io=IO();p=io.get(PLAN+AP);b=io.get(PLAN+BP);ae=io.get('china_agent:daily_ad_execution:v2:'+AP);be=io.get('china_agent:daily_ad_execution:v2:'+BP)
 for plan,execution in [(p,ae),(b,be)]:
  assert execution['status']=='done'and execution['plan_sha256']==plan['plan_sha256']==digest(plan['items'])
  byid={s['id']:s for s in execution['items']};assert len(byid)==len(plan['items'])and all(proven(i,byid[i['id']])for i in plan['items'])
 assert len(p['items'])==32 and len(b['items'])==7 and sum(i['amount_cny']for i in b['items'])==1300
 ids=sorted({i['campaign_id']for i in p['items']+b['items']}|{40945478})
 r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',headers={'Authorization':io.token,'Cache-Control':'no-cache'},params={'ids':','.join(map(str,ids))},timeout=55);r.raise_for_status();cs={c['id']:c for c in r.json()['adverts']};assert set(cs)==set(ids)
 checks=[]
 for i in p['items']:
  c=cs[i['campaign_id']];assert c['status']==9 and c['currency']=='CNY';nm={n['nm_id']:n for n in c['nm_settings']}
  if i['kind']=='ad_exclude_sku':assert i['nm_id']not in nm
  else:assert nm[i['nm_id']]['bids_kopecks'][i['placement']]==i['target_minor']
  checks.append(dict(id=i['id'],verified=True))
 assert next(n for n in cs[41298169]['nm_settings']if n['nm_id']==1473243894)['bids_kopecks']['search']==30
 frozen=io.get('china_agent:owner_report_replace:2026-11-30:r4:input')
 for action_id in frozen['withdrawn_action_ids']:
  cid,nmid=map(int,action_id.split(':'));assert any(n['nm_id']==nmid for n in cs[cid]['nm_settings'])
 assert any(n['nm_id']==1535337775 for n in cs[40945478]['nm_settings'])
 r=requests.post('https://advert-api.wildberries.ru/api/advert/v2/budget',headers={'Authorization':io.token},json={'advertIds':sorted(i['campaign_id']for i in b['items'])},timeout=55);r.raise_for_status();cash=r.json()['adverts'];assert {r['advertId']for r in cash}=={i['campaign_id']for i in b['items']}and all(r['currency']=='CNY'for r in cash)
 value=dict(status='verified',verified_at=datetime.now(timezone.utc).isoformat(),advertising_count=32,funding_count=7,funded_cny=1300,current_campaigns={str(k):v for k,v in cs.items()},current_budgets=cash,checks=checks,verified_044_search_minor=30,withdrawn_items_retained=True,panama7_retained=True,wb_writes=0)
 if io.get(ROOT)is None:assert io.create(ROOT,value)
 else:assert io.get(ROOT)['status']=='verified'
 # Do not re-execute anything: update only the original result card using verified receipts.
 a=io.get(APPROVAL+'392');io.validate_owner(a);notice=deliver_result(io,a,p,ae)
 receipt=io.get('china_agent:daily_ad_result:v2:'+AP)
 assert receipt['status']=='sent'and receipt['phase']=='verified'and receipt['message_id']==1190
 io.put(APPROVAL+'392',dict(a,status='completed',result_status='done',execution_key='china_agent:daily_ad_execution:v2:'+AP,result_message_id=1190))
 value=io.get(ROOT);value['ad_completion_message_id']=1190;value['budget_completion_message_id']=1191;value['completion_verified_at']=datetime.now(timezone.utc).isoformat();io.put(ROOT,value)
 print(json.dumps({k:value[k]for k in ['status','advertising_count','funding_count','funded_cny','verified_044_search_minor','wb_writes','ad_completion_message_id']}))
if __name__=='__main__':run()
