"""One read-only pair of WB counters for attribution revision check."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_angela_review:2026-12-05:v1'
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB());out=dict(status='reading',wb_writes=0,telegram_calls=0,data={},errors={})
 for key,path in [('v3','/adv/v3/fullstats?ids=40933588,41055480,41270309,41298169,41332083,41680341,41967612,42497529,42499736&beginDate=2026-12-04&endDate=2026-12-05'),('v4','/api/advert/v4/fullstats?advertIds=40933588,41055480,41270309,41298169,41332083,41680341,41967612,42497529,42499736&beginDate=2026-12-04&endDate=2026-12-05')]:
  try:
   for attempt in range(2):
    r=requests.get('https://advert-api.wildberries.ru'+path,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
    if r.status_code==429 and attempt==0:time.sleep(30);continue
    assert r.ok,'HTTP '+str(r.status_code);out['data'][key]=dict(data=r.json(),observed_at=stamp());break
  except Exception as ex:out['errors'][key]=str(ex)[:160]
  time.sleep(2)
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp());assert c.create(ROOT+':collection',out);print(json.dumps(dict(status=out['status'],errors=out['errors'],wb_writes=0)))
if __name__=='__main__':main()
