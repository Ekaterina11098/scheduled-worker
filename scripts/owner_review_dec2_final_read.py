"""Final read-only verification of the UI-resolved legacy campaign."""
import os,json,time
import requests
from china_cloud_cost_control import Cache,stamp
c=Cache();key='china_agent:owner_review_apply:2026-12-02:v1:ui:41187173:api_readback'
assert c.get('china_agent:owner_review_apply:2026-12-02:v1:ui:41187173')['status']=='verified'
for attempt in range(8):
 r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':'41187173'},headers={'Authorization':os.environ['WB_TOKEN_3'],'Cache-Control':'no-cache'},timeout=(10,45))
 assert r.ok,'Campaign read failed'
 cp=r.json()['adverts'][0]
 assert cp['id']==41187173 and cp['currency']=='CNY'
 if not any(n['nm_id']==1560230895 for n in cp['nm_settings']):break
 time.sleep(20)
else:raise ValueError('UI exclusion not yet reflected by public API; no write retry')
old=c.get('china_agent:owner_review_apply:2026-12-02:v5:execution')['after']['41187173']
expected=json.loads(json.dumps(old));expected['nm_settings']=[n for n in expected['nm_settings']if n['nm_id']!=1560230895]
def norm(x):return {k:x[k]for k in('id','status','currency','bid_type','settings')}|dict(nm_settings=sorted(x['nm_settings'],key=lambda n:n['nm_id']))
assert norm(cp)==norm(expected),'Unrelated campaign state changed after UI action'
c.put(key,dict(status='verified',before=old,after=cp,verified_at=stamp(),wb_writes=0,source='fresh_WB_API_after_UI_and_reload',execution_key='china_agent:owner_review_apply:2026-12-02:v1:completion'))
reg=c.get('china_agent:verified_campaign_state:v1');reg['41187173']=key;c.put('china_agent:verified_campaign_state:v1',reg)
print(json.dumps(dict(status='verified',nm_ids=[n['nm_id']for n in cp['nm_settings']],wb_writes=0)))
