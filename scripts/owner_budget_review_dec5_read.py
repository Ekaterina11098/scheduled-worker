"""One-shot read-only campaign budget snapshot."""
import os,json,time,requests
from datetime import datetime,timezone
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_budget_review:2026-12-05:v1'
def main():
 c=Cache()
 if c.get(ROOT+':collection'):return
 validate_identity(c,WB())
 def get(path,body=None):
  r=requests.request('POST' if body else 'GET','https://advert-api.wildberries.ru'+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
  assert r.ok,str(r.status_code)
  return r.json()
 listing=get('/adv/v1/promotion/count')
 ids=sorted({n['advertId']for g in listing['adverts']for n in g['advert_list']if g['status']in(9,11)})
 time.sleep(1)
 r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))},headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55);assert r.ok
 states=r.json()['adverts'];assert {s['id']for s in states}==set(ids)
 time.sleep(1)
 budgets=get('/api/advert/v2/budget',{'advertIds':ids})
 e=dict(status='complete',observed_at=stamp(),campaigns=states,budgets=budgets,wb_writes=0,telegram_calls=0)
 c.put(ROOT+':collection',e);print(json.dumps(dict(status=e['status'],count=len(ids),wb_writes=0)))
if __name__=='__main__':main()
