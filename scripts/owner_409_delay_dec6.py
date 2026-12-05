"""Read-only40933588 attribution refresh. No mutations/Telegram."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_409_delay:2026-12-06:v1'
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB());out=dict(status='reading',wb_writes=0,telegram_calls=0,data={},errors={})
 def get(path,params=None,body=None):
  for attempt in range(2):
   r=requests.request('POST'if body is not None else'GET','https://advert-api.wildberries.ru'+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
   if r.status_code==429 and attempt==0:time.sleep(25);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def save(k,fn):
  try:out['data'][k]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:out['errors'][k]=str(ex)[:180]
 save('campaign',lambda:get('/api/advert/v2/adverts',dict(ids='40933588')))
 save('budget',lambda:get('/api/advert/v2/budget',body=dict(advertIds=[40933588])))
 save('v4',lambda:get('/api/advert/v4/fullstats',dict(advertIds='40933588',beginDate='2026-11-29',endDate='2026-12-06')))
 save('v3',lambda:get('/adv/v3/fullstats',dict(ids='40933588',beginDate='2026-11-29',endDate='2026-12-06')))
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp());c.create(ROOT+':collection',out)
 print(json.dumps(dict(status=out['status'],errors=out['errors'])))
if __name__=='__main__':main()
