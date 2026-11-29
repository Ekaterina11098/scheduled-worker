"""Cached-only addition diagnostic, zero WB or Telegram calls."""
import os,json,copy
from datetime import datetime,timezone,date
os.environ['CHINA_TELEGRAM_BOT_TOKEN']=''
from china_advertising_state import AdvertisingIO
from china_advertising_v2 import history,event_time
from china_growth_placements import placement_candidates
io=AdvertisingIO();s=io.get('china_agent:advertising_source:2026-11-29:v2');v=s['full_growth_inputs']
events=history(s.get('executions',[]));end=date.fromisoformat(s['period_to'])
clean=copy.deepcopy(s);clean['executions']=[]
rows=placement_candidates(clean,v);labels={r['nm_id']:r['article']for r in v['prices']['rows']}
result=[]
for nm in sorted({r['nm_id']for r in rows}):
 es=[e for e in events if e.get('nm')==nm]
 excl=[e for e in es if e['kind']=='excluded']
 recent=[e for e in es if e['kind']in('bid','price','added','returned','relaunch')and event_time(e['at']).date()>=end]
 e=v['economics']['rows'][str(nm)]
 result.append({'nm_id':nm,'article':labels[nm],'placements':sorted({r['placement']for r in rows if r['nm_id']==nm}),'campaign_ids':sorted({r['campaign_id']for r in rows if r['nm_id']==nm}),'margin_cny':e['expected_margin_before_ads_cny'],'price_cny':e['seller_price_cny'],'profit_at_drr8_cny':e['expected_margin_before_ads_cny']-.08*e['seller_price_cny'],'excluded_events':excl,'recent_changes':recent,'latest_changes':sorted(es,key=lambda x:x['at'])[-5:]})
out={'status':'diagnosed','observed_at':datetime.now(timezone.utc).isoformat(),'actual_candidates':v.get('addition_candidates'),'potential_rows':result,'wb_writes':0,'wb_calls':0,'telegram_calls':0}
key='china_agent:owner_addition_diagnostic29:v1'
io.put(key,out)if io.get(key)else io.create(key,out)
print(json.dumps({'status':out['status'],'potential_products':len(result),'actual_candidates':len(v.get('addition_candidates',[])),'wb_calls':0,'telegram_calls':0}))
