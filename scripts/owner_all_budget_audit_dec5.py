"""Read all China campaign states, balances and dated attribution; zero writes."""
import os,time,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_all_budget_audit:2026-12-05:v1'
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB());out=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0)
 def api(path,params=None,body=None):
  for n in range(2):
   r=requests.request('POST'if body is not None else'GET','https://advert-api.wildberries.ru'+path,params=params,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
   if r.status_code==429 and n==0:time.sleep(25);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()
 def save(k,fn):
  try:out['data'][k]=dict(data=fn(),observed_at=stamp())
  except Exception as ex:out['errors'][k]=type(ex).__name__+': '+str(ex)[:160]
  c.put(ROOT+':collection',out)
 listing=api('/adv/v1/promotion/count');ids=sorted({x['advertId']for g in listing['adverts']if g['status']in(4,9,11)for x in g['advert_list']})
 save('campaigns',lambda:api('/api/advert/v2/adverts',dict(ids=','.join(map(str,ids)))))
 save('budgets',lambda:api('/api/advert/v2/budget',body=dict(advertIds=ids)))
 save('v4',lambda:api('/api/advert/v4/fullstats',dict(advertIds=','.join(map(str,ids)),beginDate='2026-12-02',endDate='2026-12-05')))
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp());c.put(ROOT+':collection',out)
 print(json.dumps(dict(status=out['status'],errors=out['errors'],campaigns=len(ids),wb_writes=0)))
if __name__=='__main__':main()
