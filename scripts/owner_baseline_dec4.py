"""One read-only post-package advertising baseline, typed WB orders preserved."""
import json,os,requests
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
ROOT='china_agent:owner_package:2026-12-04:v1'
def main():
 c=Cache();e=c.get(ROOT+':execution');assert e['status']=='verified'
 key=ROOT+':monitoring_baseline'
 if c.get(key):print('Baseline exists; no collection replay');return
 validate_identity(c,WB());ids=sorted(set(e['after'])|{str(e['new_campaign_id'])})
 r=requests.get('https://advert-api.wildberries.ru/api/advert/v4/fullstats',params={'advertIds':','.join(ids),'beginDate':'2026-12-04','endDate':'2026-12-04'},headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,'Typed baseline HTTP '+str(r.status_code)
 data=r.json();assert isinstance(data,dict)and isinstance(data.get('rows'),list);rows=data['rows']
 assert all(str(v['advertId'])in ids and v['currency']=='CNY'and v['conversionType']in('direct','associated','multicard')for v in rows)
 seen={str(x['advertId'])for x in rows};out=dict(status='complete',observed_at=stamp(),execution_key=ROOT+':execution',rows=rows,requested_campaign_ids=ids,missing_campaign_ids=sorted(set(ids)-seen),missing_is_unknown_not_zero=True,wb_writes=0,telegram_calls=0,counter_basis='Cumulative WB attribution observed after package; changes-to-baseline interval not separately measured. Future deltas include late attribution, not proved click cohorts.',target_drr_pct=5,comparison='Same SKU aggregate across all campaigns; direct, associated and multicard purchases separately; track spend, views, clicks and general orders. Never sum overlapping campaign-attributed purchases as cabinet organic orders.')
 assert c.create(key,out);assert c.get(key)==out
 print(json.dumps(dict(status='complete',rows=len(rows),missing_campaign_ids=out['missing_campaign_ids'],observed_at=out['observed_at'])))
if __name__=='__main__':main()