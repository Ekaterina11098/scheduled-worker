"""One owner-authorized read of actual WB warehouse inventory, no writes."""
import os,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_optimization5:2026-12-01:v1'
c=Cache();assert c.get(ROOT+':request')['readonly'];assert c.get(ROOT+':fbo_stock')is None
validate_identity(c,WB())
r=requests.get('https://statistics-api.wildberries.ru/api/v1/supplier/stocks',params={'dateFrom':'2026-01-01'},headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60))
assert r.ok,'FBO stock HTTP '+str(r.status_code)
data=r.json();assert isinstance(data,list)
c.put(ROOT+':fbo_stock',dict(status='complete',observed_at=stamp(),rows=data,wb_writes=0,telegram_calls=0))
print(json.dumps(dict(status='complete',rows=len(data),wb_writes=0)))
