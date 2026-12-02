"""Read-only confirmation of manual permanent deletion before conditional replacement."""
import os,json,time
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
import requests
ROOT='china_agent:owner_539_replacement:2026-12-02:v1'
c=Cache();a=c.get(ROOT+':request');assert a['owner_id']==5122667182 and a['verify_manual_deletion']
assert not c.get(ROOT+':discovery');validate_identity(c,WB());e=dict(status='reading',data={},wb_writes=0,telegram_calls=0,started_at=stamp());assert c.create(ROOT+':discovery',e)
for kind,search in [('list','1473243449'),('trash','1473243449'),('list','539-AdaBag-coffee'),('trash','539-AdaBag-coffee')]:
 time.sleep(1);r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/'+kind,headers={'Authorization':os.environ['WB_TOKEN_3']},json=dict(settings=dict(sort=dict(ascending=False),cursor=dict(limit=100),filter=dict(textSearch=search,withPhoto=-1))),timeout=(10,55));assert r.ok;data=r.json();e['data'][kind+':'+search]=data;c.put(ROOT+':discovery',e)
e.update(status='complete',completed_at=stamp(),old_card_present=any(x.get('nmID')==1473243449 for d in e['data'].values()for x in d.get('cards',[])),exact_original_vendor_cards=[x for d in e['data'].values()for x in d.get('cards',[])if x.get('vendorCode')=='539-AdaBag-coffee'])
c.put(ROOT+':discovery',e);print(json.dumps(dict(status=e['status'],old_card_present=e['old_card_present'],wb_writes=0)))
